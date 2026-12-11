from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import User
from app.schemas import Credentials, ErrorRead, TokenRead, UserRead, VALIDATION_RESPONSE
from app.security import CurrentUser, Database, auth_error, hash_password, issue_token, verify_password


router = APIRouter(prefix="/auth", tags=["Аккаунт"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserRead,
    summary="Создать аккаунт",
    responses={409: {"model": ErrorRead, "description": "Логин уже занят"}, 422: VALIDATION_RESPONSE},
)
async def register(payload: Credentials, db: Database) -> UserRead:
    user = User(username=payload.username, password_hash=await hash_password(payload.password))
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if await db.scalar(select(User.id).where(User.username == payload.username)) is not None:
            raise HTTPException(409, "Этот логин уже занят.") from None
        raise
    return UserRead.model_validate(user)


@router.post(
    "/login",
    response_model=TokenRead,
    summary="Войти и получить JWT",
    responses={401: {"model": ErrorRead, "description": "Неверный логин или пароль"}, 422: VALIDATION_RESPONSE},
)
async def login(payload: Credentials, request: Request, db: Database) -> TokenRead:
    user = await db.scalar(select(User).where(User.username == payload.username))
    stored_hash = user.password_hash if user else request.app.state.dummy_password_hash
    valid = await verify_password(payload.password, stored_hash)
    if user is None or not valid:
        raise auth_error("Неверный логин или пароль.")

    token = issue_token(user.id, request.app.state.jwt_secret, request.app.state.token_minutes)
    return TokenRead(access_token=token, user=UserRead.model_validate(user))


@router.get(
    "/me",
    response_model=UserRead,
    summary="Узнать, кто вошёл",
    responses={401: {"model": ErrorRead, "description": "Требуется вход"}},
)
async def current_profile(user: CurrentUser) -> UserRead:
    return UserRead.model_validate(user)
