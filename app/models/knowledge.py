from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import EmbeddingType


class KnowledgeSourceType(StrEnum):
    MANUAL = "manual"
    ADMIN_REPLY = "admin_reply"
    IMPORT = "import"


class KnowledgeStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    ARCHIVED = "archived"


class QuestionEventStatus(StrEnum):
    ANSWERED = "answered"
    ESCALATED = "escalated"


class AdminReplyCandidateStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    normalized_question: Mapped[str] = mapped_column(Text, index=True)
    answer: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(EmbeddingType())
    source_type: Mapped[str] = mapped_column(String(32), default=KnowledgeSourceType.MANUAL.value)
    status: Mapped[str] = mapped_column(String(32), default=KnowledgeStatus.DRAFT.value)
    created_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    usage_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    archive_reason: Mapped[str | None] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(String(32), default="ok")

    chat = relationship("Chat")


class QuestionEvent(Base):
    __tablename__ = "question_events"
    __table_args__ = (
        UniqueConstraint("chat_id", "telegram_message_id", name="uq_question_event_chat_message"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    telegram_message_id: Mapped[int] = mapped_column(BigInteger, index=True)
    question_text: Mapped[str] = mapped_column(Text)
    normalized_question: Mapped[str] = mapped_column(Text)
    matched_knowledge_item_id: Mapped[int | None] = mapped_column(ForeignKey("knowledge_items.id"))
    similarity_score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(32))
    query_embedding: Mapped[list[float] | None] = mapped_column(EmbeddingType(), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    admin_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    notification_suppressed_reason: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AdminReplyCandidate(Base):
    __tablename__ = "admin_reply_candidates"
    __table_args__ = (
        UniqueConstraint("chat_id", "reply_message_id", name="uq_candidate_chat_reply_message"),
        Index(
            "uq_candidate_one_approved_per_event",
            "question_event_id",
            unique=True,
            postgresql_where=text("status = 'approved' AND question_event_id IS NOT NULL"),
            sqlite_where=text("status = 'approved' AND question_event_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id"), index=True)
    question_event_id: Mapped[int | None] = mapped_column(
        ForeignKey("question_events.id"), index=True
    )
    admin_id: Mapped[int] = mapped_column(ForeignKey("admins.id"), index=True)
    original_message_id: Mapped[int] = mapped_column(BigInteger, index=True)
    reply_message_id: Mapped[int] = mapped_column(BigInteger, index=True)
    extracted_question: Mapped[str] = mapped_column(Text)
    extracted_answer: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default=AdminReplyCandidateStatus.PENDING.value)
    knowledge_item_id: Mapped[int | None] = mapped_column(ForeignKey("knowledge_items.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class KnowledgePhrase(Base):
    __tablename__ = "knowledge_phrases"
    __table_args__ = (
        UniqueConstraint("knowledge_item_id", "normalized_text", name="uq_phrase_item_normalized"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    knowledge_item_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_items.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    normalized_text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(EmbeddingType())
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    embedding_model: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    item: Mapped[KnowledgeItem] = relationship()


class KnowledgeItemRevision(Base):
    __tablename__ = "knowledge_item_revisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    knowledge_item_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_items.id", ondelete="CASCADE"), index=True
    )
    changed_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    change_type: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AnswerFeedback(Base):
    __tablename__ = "answer_feedback"
    __table_args__ = (UniqueConstraint("question_event_id", name="uq_feedback_question_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    question_event_id: Mapped[int] = mapped_column(
        ForeignKey("question_events.id", ondelete="CASCADE"), index=True
    )
    knowledge_item_id: Mapped[int] = mapped_column(ForeignKey("knowledge_items.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    is_helpful: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class KnowledgeReviewFlag(Base):
    __tablename__ = "knowledge_review_flags"

    id: Mapped[int] = mapped_column(primary_key=True)
    knowledge_item_id: Mapped[int] = mapped_column(ForeignKey("knowledge_items.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="open")
    reason: Mapped[str] = mapped_column(String(128), default="negative_feedback")
    negative_count: Mapped[int] = mapped_column(Integer, default=0)
    resolved_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    resolution: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BackupRun(Base):
    __tablename__ = "backup_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    backup_type: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    filename: Mapped[str | None] = mapped_column(String(512))
    checksum: Mapped[str | None] = mapped_column(String(64))
    size: Mapped[int | None] = mapped_column(BigInteger)
    created_by_admin_id: Mapped[int | None] = mapped_column(ForeignKey("admins.id"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    offsite_status: Mapped[str] = mapped_column(String(32), default="disabled")
    offsite_key: Mapped[str | None] = mapped_column(String(1024))
    offsite_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
