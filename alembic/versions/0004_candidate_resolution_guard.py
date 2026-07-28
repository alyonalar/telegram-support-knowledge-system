"""allow only one approved candidate per question event

Revision ID: 0004_candidate_resolution_guard
Revises: 0003_operations_and_safety
Create Date: 2026-07-27
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_candidate_resolution_guard"
down_revision: str | None = "0003_operations_and_safety"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT question_event_id
                FROM admin_reply_candidates
                WHERE status = 'approved' AND question_event_id IS NOT NULL
                GROUP BY question_event_id
                HAVING count(*) > 1
            ) THEN
                RAISE EXCEPTION
                    'multiple approved admin reply candidates exist for one question event';
            END IF;
        END
        $$;
        """)
    op.create_index(
        "uq_candidate_one_approved_per_event",
        "admin_reply_candidates",
        ["question_event_id"],
        unique=True,
        postgresql_where=sa.text("status = 'approved' AND question_event_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_candidate_one_approved_per_event",
        table_name="admin_reply_candidates",
    )
