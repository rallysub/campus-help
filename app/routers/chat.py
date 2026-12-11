from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status
from sqlalchemy import select, update

from app.models import Message, Session, User
from app.schemas import ChatSessionRead, ErrorRead, MessageCreate, MessagePairRead, MessageRead, VALIDATION_RESPONSE
from app.security import CurrentUser, Database
from app.services.bot import get_reply


router = APIRouter(
    prefix="/chat",
    tags=["Диалоги"],
    responses={401: {"model": ErrorRead, "description": "Требуется вход"}},
)
SESSION_ERRORS = {
    404: {"model": ErrorRead, "description": "Диалог не найден"},
    422: VALIDATION_RESPONSE,
}


async def owned_session(session_id: int, user: User, db: Database) -> Session:
    session = await db.scalar(select(Session).where(Session.id == session_id, Session.user_id == user.id))
    if session is None:
        raise HTTPException(404, "Диалог не найден.")
    return session


@router.post("/session", status_code=status.HTTP_201_CREATED, response_model=ChatSessionRead, summary="Начать новый диалог")
async def create_session(user: CurrentUser, db: Database) -> ChatSessionRead:
    session = Session(user_id=user.id)
    db.add(session)
    await db.commit()
    return ChatSessionRead.model_validate(session)


@router.get("/sessions", response_model=list[ChatSessionRead], summary="Показать мои диалоги")
async def list_sessions(user: CurrentUser, db: Database) -> list[ChatSessionRead]:
    sessions = await db.scalars(select(Session).where(Session.user_id == user.id).order_by(Session.id.desc()))
    return [ChatSessionRead.model_validate(session) for session in sessions]


@router.get(
    "/history/{session_id}",
    response_model=list[MessageRead],
    summary="Прочитать историю диалога",
    responses=SESSION_ERRORS,
)
async def history(
    session_id: Annotated[int, Path(gt=0, le=9_007_199_254_740_991)],
    user: CurrentUser,
    db: Database,
) -> list[MessageRead]:
    session = await owned_session(session_id, user, db)
    messages = await db.scalars(select(Message).where(Message.session_id == session.id).order_by(Message.id))
    return [MessageRead.model_validate(message) for message in messages]


@router.post(
    "/message",
    status_code=status.HTTP_201_CREATED,
    response_model=MessagePairRead,
    summary="Отправить сообщение и получить ответ",
    responses=SESSION_ERRORS,
)
async def post_message(payload: MessageCreate, user: CurrentUser, db: Database) -> MessagePairRead:
    session = await owned_session(payload.session_id, user, db)
    user_message = Message(session_id=session.id, sender="user", text=payload.text)
    bot_message = Message(session_id=session.id, sender="bot", text=get_reply(payload.text))
    db.add_all([user_message, bot_message])

    if session.title is None:
        title = " ".join(payload.text.split())
        if len(title) > 55:
            title = title[:54].rstrip() + "…"
        await db.execute(
            update(Session).where(Session.id == session.id, Session.title.is_(None)).values(title=title)
        )

    await db.flush()
    await db.refresh(session)
    pair = MessagePairRead(
        user_message=MessageRead.model_validate(user_message),
        bot_message=MessageRead.model_validate(bot_message),
        session=ChatSessionRead.model_validate(session),
    )
    await db.commit()
    return pair
