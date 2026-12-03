"""deployment dependencies column

Revision ID: 20260628_dep_deps
Revises: 20260615100000
Create Date: 2026-06-28 16:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260628_dep_deps"
down_revision: str | None = "20260615100000"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "inference_deployments",
        sa.Column("dependencies", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("inference_deployments", "dependencies")
