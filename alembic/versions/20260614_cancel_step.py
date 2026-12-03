"""cancel from step id on runs

Revision ID: ml_cancel_step
Revises: ml_run_logs
Create Date: 2026-06-14

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "ml_cancel_step"
down_revision: str | Sequence[str] | None = "ml_run_logs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "experiment_runs",
        sa.Column("cancel_from_step_id", sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("experiment_runs", "cancel_from_step_id")
