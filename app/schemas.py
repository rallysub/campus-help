from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UTCDateTime = Annotated[datetime, AfterValidator(as_utc)]
SessionId = Annotated[int, Field(strict=True, gt=0, le=9_007_199_254_740_991)]
Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=32,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$",
    ),
]
MessageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Username
    password: Annotated[str, Field(min_length=8, max_length=128)]

    @field_validator("password")
    @classmethod
    def password_has_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Пароль не может состоять только из пробелов.")
        return value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class TokenRead(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserRead


class ChatSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    created_at: UTCDateTime


class MessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: SessionId
    text: MessageText


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    sender: Literal["user", "bot"]
    text: str
    created_at: UTCDateTime


class MessagePairRead(BaseModel):
    user_message: MessageRead
    bot_message: MessageRead
    session: ChatSessionRead


class ErrorRead(BaseModel):
    detail: str


class ValidationIssue(BaseModel):
    field: str
    message: str


class ValidationErrorRead(BaseModel):
    detail: list[ValidationIssue]


VALIDATION_RESPONSE = {"model": ValidationErrorRead, "description": "Некорректные данные"}
