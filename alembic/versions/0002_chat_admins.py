"""add chat admins

Revision ID: 0002_chat_admins
Revises: 0001_initial
Create Date: 2026-07-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_chat_admins"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_admins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("chat_id", sa.Integer(), sa.ForeignKey("chats.id"), nullable=False),
        sa.Column("admin_id", sa.Integer(), sa.ForeignKey("admins.id"), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("chat_id", "admin_id", name="uq_chat_admins_chat_admin"),
    )
    op.create_index("ix_chat_admins_chat_id", "chat_admins", ["chat_id"])
    op.create_index("ix_chat_admins_admin_id", "chat_admins", ["admin_id"])
    op.execute("""
        INSERT INTO chat_admins (chat_id, admin_id, is_active)
        SELECT id, fallback_admin_id, true
        FROM chats
        WHERE fallback_admin_id IS NOT NULL
        ON CONFLICT (chat_id, admin_id) DO NOTHING
        """)


def downgrade() -> None:
    op.drop_index("ix_chat_admins_admin_id", table_name="chat_admins")
    op.drop_index("ix_chat_admins_chat_id", table_name="chat_admins")
    op.drop_table("chat_admins")
