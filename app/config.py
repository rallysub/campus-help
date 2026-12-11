import os
from dataclasses import dataclass
from pathlib import Path
from secrets import token_hex


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_URL = f"sqlite+aiosqlite:///{ROOT / 'campus.sqlite3'}"


@dataclass(frozen=True)
class Settings:
    database_url: str = DEFAULT_DATABASE_URL
    jwt_secret: str | None = None
    token_minutes: int = 60

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.environ.get("CHAT_DATABASE_URL", DEFAULT_DATABASE_URL),
            jwt_secret=os.environ.get("CHAT_JWT_SECRET"),
        )


def resolve_jwt_secret(settings: Settings) -> str:
    if settings.jwt_secret is not None:
        if len(settings.jwt_secret.encode("utf-8")) < 32:
            raise ValueError("CHAT_JWT_SECRET должен содержать минимум 32 байта.")
        return settings.jwt_secret

    path = ROOT / ".jwt_key"
    if not path.exists():
        temporary = ROOT / f".jwt_key.{token_hex(8)}.tmp"
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "w", encoding="ascii") as stream:
                stream.write(token_hex(32))
            try:
                os.link(temporary, path)
            except FileExistsError:
                pass
        finally:
            temporary.unlink()
    secret = path.read_text(encoding="ascii").strip()
    if len(secret) != 64:
        raise ValueError("Некорректный локальный ключ JWT.")
    return secret
