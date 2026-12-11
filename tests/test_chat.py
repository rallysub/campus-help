import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.security import ALGORITHM, ISSUER
from app.services.bot import FALLBACK


def test_create_session(client: TestClient, headers: dict[str, str]) -> None:
    response = client.post("/chat/session", headers=headers)
    assert response.status_code == 201
    session = response.json()
    assert session["id"] > 0
    assert session["title"] is None
    assert session["created_at"].endswith("Z")
    assert client.get("/chat/sessions", headers=headers).json() == [session]
    assert client.get(f"/chat/history/{session['id']}", headers=headers).json() == []


def test_message_saves_both_records(client: TestClient, headers: dict[str, str]) -> None:
    session_id = client.post("/chat/session", headers=headers).json()["id"]
    text = "Как сдать домашнее задание?"
    response = client.post("/chat/message", headers=headers, json={"session_id": session_id, "text": f"  {text}  "})
    assert response.status_code == 201
    pair = response.json()
    assert pair["user_message"]["sender"] == "user"
    assert pair["user_message"]["text"] == text
    assert pair["bot_message"]["sender"] == "bot"
    assert "Отправить на проверку" in pair["bot_message"]["text"]
    assert pair["user_message"]["id"] < pair["bot_message"]["id"]
    assert pair["session"]["title"] == text

    history = client.get(f"/chat/history/{session_id}", headers=headers)
    assert history.status_code == 200
    assert history.json() == [pair["user_message"], pair["bot_message"]]


def test_history_requires_its_owner(client: TestClient, headers: dict[str, str], login_as) -> None:
    session_id = client.post("/chat/session", headers=headers).json()["id"]
    path = f"/chat/history/{session_id}"
    other = login_as("another")
    assert client.get(path).status_code == 401
    assert client.get(path, headers=other).status_code == 404
    assert client.post("/chat/message", headers=other, json={"session_id": session_id, "text": "Привет!"}).status_code == 404
    assert client.get("/chat/sessions", headers=other).json() == []
    assert client.get(path, headers=headers).json() == []


@pytest.mark.parametrize("text", ["", " \t\n ", "а" * 1001])
def test_invalid_text_writes_nothing(client: TestClient, headers: dict[str, str], text: str) -> None:
    session_id = client.post("/chat/session", headers=headers).json()["id"]
    response = client.post("/chat/message", headers=headers, json={"session_id": session_id, "text": text})
    assert response.status_code == 422
    assert response.json()["detail"][0]["field"] == "text"
    assert client.get(f"/chat/history/{session_id}", headers=headers).json() == []


def test_invalid_and_missing_session(client: TestClient, headers: dict[str, str]) -> None:
    for value in ("abc", "0", "999999999999999999999"):
        assert client.get(f"/chat/history/{value}", headers=headers).status_code == 422
    assert client.get("/chat/history/500", headers=headers).status_code == 404
    for value in (True, "1"):
        assert client.post("/chat/message", headers=headers, json={"session_id": value, "text": "Привет"}).status_code == 422


def test_fallback_and_history_order(client: TestClient, headers: dict[str, str]) -> None:
    session_id = client.post("/chat/session", headers=headers).json()["id"]
    pairs = []
    for text in ("Который час?", "Где скачать СЕРТИФИКАТ?"):
        response = client.post("/chat/message", headers=headers, json={"session_id": session_id, "text": text})
        assert response.status_code == 201
        pairs.append(response.json())
    assert pairs[0]["bot_message"]["text"] == FALLBACK
    assert "скачать сертификат в PDF" in pairs[1]["bot_message"]["text"]
    assert pairs[1]["session"]["title"] == "Который час?"
    history = client.get(f"/chat/history/{session_id}", headers=headers).json()
    assert history == [message for pair in pairs for message in (pair["user_message"], pair["bot_message"])]


def test_login_duplicates_and_expired_jwt(client: TestClient, headers: dict[str, str]) -> None:
    assert client.post("/auth/register", json={"username": "STUDENT", "password": "another-password"}).status_code == 409
    assert client.post("/auth/login", json={"username": "student", "password": "wrong-password"}).status_code == 401
    profile = client.get("/auth/me", headers=headers).json()
    assert profile["username"] == "student"

    now = datetime.now(timezone.utc)
    expired = jwt.encode(
        {
            "sub": str(profile["id"]),
            "iss": ISSUER,
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        client.app.state.jwt_secret,
        algorithm=ALGORITHM,
    )
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_pair_rolls_back_when_bot_insert_fails(client: TestClient, headers: dict[str, str], tmp_path: Path) -> None:
    session_id = client.post("/chat/session", headers=headers).json()["id"]
    with sqlite3.connect(tmp_path / "test.sqlite3") as db:
        db.execute(
            """
            CREATE TRIGGER reject_bot BEFORE INSERT ON messages
            WHEN NEW.sender = 'bot'
            BEGIN
                SELECT RAISE(ABORT, 'forced test error');
            END
            """
        )

    response = client.post("/chat/message", headers=headers, json={"session_id": session_id, "text": "Привет!"})
    assert response.status_code == 500
    assert client.get(f"/chat/history/{session_id}", headers=headers).json() == []
    assert client.get("/chat/sessions", headers=headers).json()[0]["title"] is None
