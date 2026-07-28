"""track encrypted off-site backup replication

Revision ID: 0005_offsite_backup_status
Revises: 0004_candidate_resolution_guard
Create Date: 2026-07-27
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_offsite_backup_status"
down_revision: str | None = "0004_candidate_resolution_guard"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "backup_runs",
        sa.Column("offsite_status", sa.String(32), nullable=False, server_default="disabled"),
    )
    op.add_column("backup_runs", sa.Column("offsite_key", sa.String(1024)))
    op.add_column("backup_runs", sa.Column("offsite_error", sa.Text()))


def downgrade() -> None:
    op.drop_column("backup_runs", "offsite_error")
    op.drop_column("backup_runs", "offsite_key")
    op.drop_column("backup_runs", "offsite_status")
