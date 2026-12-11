from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.database import get_db
from app.models import User


ALGORITHM = "HS256"
ISSUER = "campus-help"
password_hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False)
Database = Annotated[AsyncSession, Depends(get_db)]


async def hash_password(password: str) -> str:
    return await run_in_threadpool(password_hasher.hash, password)


async def verify_password(password: str, password_hash: str) -> bool:
    try:
        return await run_in_threadpool(password_hasher.verify, password_hash, password)
    except VerifyMismatchError:
        return False


def issue_token(user_id: int, secret: str, minutes: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "iss": ISSUER, "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def auth_error(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Database,
) -> User:
    if credentials is None:
        raise auth_error("Войдите в аккаунт.")
    try:
        claims = jwt.decode(
            credentials.credentials,
            request.app.state.jwt_secret,
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["exp", "iat", "iss", "sub"]},
        )
        user_id = int(claims["sub"])
        if not 0 < user_id <= 9_007_199_254_740_991:
            raise ValueError
    except (jwt.InvalidTokenError, ValueError):
        raise auth_error("Войдите снова. Срок входа мог истечь.") from None

    user = await db.get(User, user_id)
    if user is None:
        raise auth_error("Войдите снова.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
