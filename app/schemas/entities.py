from datetime import datetime, time

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class AdminCreate(BaseModel):
    telegram_id: int
    username: str | None = None
    full_name: str | None = None


class AdminUpdate(BaseModel):
    username: str | None = None
    full_name: str | None = None
    is_active: bool | None = None


class AdminRead(ORMModel):
    id: int
    telegram_id: int
    username: str | None
    full_name: str | None
    is_active: bool
    role: str
    created_at: datetime


class ChatCreate(BaseModel):
    telegram_chat_id: int
    title: str | None = None
    bot_username: str
    fallback_admin_id: int | None = None
    confidence_threshold: float = Field(default=0.55, ge=0, le=1)
    timezone: str = "Asia/Qyzylorda"
    quiet_hours_start: time = time(22, 0)
    quiet_hours_end: time = time(9, 0)


class ChatUpdate(BaseModel):
    title: str | None = None
    bot_username: str | None = None
    fallback_admin_id: int | None = None
    confidence_threshold: float | None = Field(default=None, ge=0, le=1)
    is_active: bool | None = None
    timezone: str | None = None
    quiet_hours_start: time | None = None
    quiet_hours_end: time | None = None
    escalation_cooldown_seconds: int | None = Field(default=None, ge=0, le=86400)
    duplicate_question_threshold: float | None = Field(default=None, ge=0, le=1)


class ChatRead(ORMModel):
    id: int
    telegram_chat_id: int
    title: str | None
    bot_username: str
    fallback_admin_id: int | None
    confidence_threshold: float
    is_active: bool
    timezone: str
    quiet_hours_start: time
    quiet_hours_end: time
    escalation_muted_until: datetime | None
    escalation_cooldown_seconds: int
    duplicate_question_threshold: float
    created_at: datetime


class ChatAdminRead(ORMModel):
    id: int
    telegram_id: int
    username: str | None
    full_name: str | None
    is_active: bool
    role: str


class ChatAdminSettings(BaseModel):
    receive_escalations: bool
