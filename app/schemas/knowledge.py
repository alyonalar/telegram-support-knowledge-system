from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class KnowledgeItemCreate(BaseModel):
    chat_id: int
    question: str = Field(min_length=1, max_length=4000)
    answer: str = Field(min_length=1, max_length=12000)
    source_type: str = "manual"
    status: str = "draft"
    created_by_admin_id: int | None = None


class KnowledgeItemUpdate(BaseModel):
    question: str | None = Field(default=None, min_length=1, max_length=4000)
    answer: str | None = Field(default=None, min_length=1, max_length=12000)
    status: str | None = None


class KnowledgeItemRead(ORMModel):
    id: int
    chat_id: int
    question: str
    normalized_question: str
    answer: str
    source_type: str
    status: str
    created_by_admin_id: int | None
    usage_count: int
    created_at: datetime
    updated_at: datetime


class KnowledgePhraseCreate(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class KnowledgePhraseRead(ORMModel):
    id: int
    knowledge_item_id: int
    text: str
    normalized_text: str
    is_primary: bool
    embedding_model: str | None
    created_at: datetime


class KnowledgeRevisionRead(ORMModel):
    id: int
    knowledge_item_id: int
    changed_by_admin_id: int | None
    change_type: str
    snapshot: dict
    created_at: datetime


class QuestionEventRead(ORMModel):
    id: int
    chat_id: int
    user_id: int
    telegram_message_id: int
    question_text: str
    normalized_question: str
    matched_knowledge_item_id: int | None
    similarity_score: float | None
    status: str
    created_at: datetime
