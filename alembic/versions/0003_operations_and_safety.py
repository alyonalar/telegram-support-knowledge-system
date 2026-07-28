"""roles, operations, feedback, revisions and phrase search

Revision ID: 0003_operations_and_safety
Revises: 0002_chat_admins
Create Date: 2026-07-20
"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa

from alembic import op

revision: str = "0003_operations_and_safety"
down_revision: str | None = "0002_chat_admins"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "admins", sa.Column("role", sa.String(32), nullable=False, server_default="admin")
    )
    op.add_column(
        "chat_admins",
        sa.Column("receive_escalations", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "chats",
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Qyzylorda"),
    )
    op.add_column(
        "chats",
        sa.Column("quiet_hours_start", sa.Time(), nullable=False, server_default="22:00:00"),
    )
    op.add_column(
        "chats", sa.Column("quiet_hours_end", sa.Time(), nullable=False, server_default="09:00:00")
    )
    op.add_column("chats", sa.Column("escalation_muted_until", sa.DateTime(timezone=True)))
    op.add_column(
        "chats",
        sa.Column(
            "escalation_cooldown_seconds", sa.Integer(), nullable=False, server_default="600"
        ),
    )
    op.add_column(
        "chats",
        sa.Column(
            "duplicate_question_threshold", sa.Float(), nullable=False, server_default="0.85"
        ),
    )

    op.add_column("knowledge_items", sa.Column("archived_at", sa.DateTime(timezone=True)))
    op.add_column(
        "knowledge_items",
        sa.Column("archived_by_admin_id", sa.Integer(), sa.ForeignKey("admins.id")),
    )
    op.add_column("knowledge_items", sa.Column("archive_reason", sa.Text()))
    op.add_column(
        "knowledge_items",
        sa.Column("review_status", sa.String(32), nullable=False, server_default="ok"),
    )

    op.add_column("question_events", sa.Column("query_embedding", pgvector.sqlalchemy.Vector(1536)))
    op.add_column("question_events", sa.Column("resolved_at", sa.DateTime(timezone=True)))
    op.add_column(
        "question_events",
        sa.Column("resolved_by_admin_id", sa.Integer(), sa.ForeignKey("admins.id")),
    )
    op.add_column(
        "question_events",
        sa.Column("admin_notified", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("question_events", sa.Column("notification_suppressed_reason", sa.String(64)))
    op.create_unique_constraint(
        "uq_question_event_chat_message", "question_events", ["chat_id", "telegram_message_id"]
    )

    op.add_column(
        "admin_reply_candidates",
        sa.Column("question_event_id", sa.Integer(), sa.ForeignKey("question_events.id")),
    )
    op.create_index(
        "ix_admin_reply_candidates_question_event_id",
        "admin_reply_candidates",
        ["question_event_id"],
    )
    op.create_unique_constraint(
        "uq_candidate_chat_reply_message", "admin_reply_candidates", ["chat_id", "reply_message_id"]
    )

    op.create_table(
        "knowledge_phrases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "knowledge_item_id",
            sa.Integer(),
            sa.ForeignKey("knowledge_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("normalized_text", sa.Text(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(1536), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("embedding_model", sa.String(128)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "knowledge_item_id", "normalized_text", name="uq_phrase_item_normalized"
        ),
    )
    op.create_index(
        "ix_knowledge_phrases_knowledge_item_id", "knowledge_phrases", ["knowledge_item_id"]
    )
    op.create_index(
        "ix_knowledge_phrases_embedding",
        "knowledge_phrases",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.drop_index("ix_knowledge_items_embedding", table_name="knowledge_items")
    op.execute("""
        INSERT INTO knowledge_phrases
            (knowledge_item_id, text, normalized_text, embedding, is_primary, created_at)
        SELECT id, question, normalized_question, embedding, true, created_at
        FROM knowledge_items
        """)

    op.create_table(
        "knowledge_item_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "knowledge_item_id",
            sa.Integer(),
            sa.ForeignKey("knowledge_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("changed_by_admin_id", sa.Integer(), sa.ForeignKey("admins.id")),
        sa.Column("change_type", sa.String(64), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_knowledge_item_revisions_knowledge_item_id",
        "knowledge_item_revisions",
        ["knowledge_item_id"],
    )

    op.create_table(
        "answer_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "question_event_id",
            sa.Integer(),
            sa.ForeignKey("question_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "knowledge_item_id", sa.Integer(), sa.ForeignKey("knowledge_items.id"), nullable=False
        ),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("is_helpful", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("question_event_id", name="uq_feedback_question_event"),
    )
    op.create_index(
        "ix_answer_feedback_question_event_id", "answer_feedback", ["question_event_id"]
    )
    op.create_index(
        "ix_answer_feedback_knowledge_item_id", "answer_feedback", ["knowledge_item_id"]
    )
    op.create_index("ix_answer_feedback_user_id", "answer_feedback", ["user_id"])

    op.create_table(
        "knowledge_review_flags",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "knowledge_item_id", sa.Integer(), sa.ForeignKey("knowledge_items.id"), nullable=False
        ),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
        sa.Column("reason", sa.String(128), nullable=False, server_default="negative_feedback"),
        sa.Column("negative_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("resolved_by_admin_id", sa.Integer(), sa.ForeignKey("admins.id")),
        sa.Column("resolution", sa.String(64)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_knowledge_review_flags_knowledge_item_id",
        "knowledge_review_flags",
        ["knowledge_item_id"],
    )

    op.create_table(
        "backup_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("backup_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("filename", sa.String(512)),
        sa.Column("checksum", sa.String(64)),
        sa.Column("size", sa.BigInteger()),
        sa.Column("created_by_admin_id", sa.Integer(), sa.ForeignKey("admins.id")),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error_message", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )


def downgrade() -> None:
    op.drop_table("backup_runs")
    op.drop_index(
        "ix_knowledge_review_flags_knowledge_item_id", table_name="knowledge_review_flags"
    )
    op.drop_table("knowledge_review_flags")
    op.drop_index("ix_answer_feedback_user_id", table_name="answer_feedback")
    op.drop_index("ix_answer_feedback_knowledge_item_id", table_name="answer_feedback")
    op.drop_index("ix_answer_feedback_question_event_id", table_name="answer_feedback")
    op.drop_table("answer_feedback")
    op.drop_index(
        "ix_knowledge_item_revisions_knowledge_item_id", table_name="knowledge_item_revisions"
    )
    op.drop_table("knowledge_item_revisions")
    op.drop_index("ix_knowledge_phrases_embedding", table_name="knowledge_phrases")
    op.create_index(
        "ix_knowledge_items_embedding",
        "knowledge_items",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.drop_index("ix_knowledge_phrases_knowledge_item_id", table_name="knowledge_phrases")
    op.drop_table("knowledge_phrases")
    op.drop_constraint("uq_candidate_chat_reply_message", "admin_reply_candidates", type_="unique")
    op.drop_index(
        "ix_admin_reply_candidates_question_event_id", table_name="admin_reply_candidates"
    )
    op.drop_column("admin_reply_candidates", "question_event_id")
    op.drop_constraint("uq_question_event_chat_message", "question_events", type_="unique")
    for column in (
        "notification_suppressed_reason",
        "admin_notified",
        "resolved_by_admin_id",
        "resolved_at",
        "query_embedding",
    ):
        op.drop_column("question_events", column)
    for column in ("review_status", "archive_reason", "archived_by_admin_id", "archived_at"):
        op.drop_column("knowledge_items", column)
    for column in (
        "duplicate_question_threshold",
        "escalation_cooldown_seconds",
        "escalation_muted_until",
        "quiet_hours_end",
        "quiet_hours_start",
        "timezone",
    ):
        op.drop_column("chats", column)
    op.drop_column("chat_admins", "receive_escalations")
    op.drop_column("admins", "role")
