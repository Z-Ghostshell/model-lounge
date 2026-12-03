"""dataset artifacts table

Revision ID: 20260613120000
Revises: 20260610120000
Create Date: 2026-06-13 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260613120000"
down_revision: str | None = "20260610120000"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dataset_artifacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("experiment_id", sa.String(length=36), nullable=False),
        sa.Column("experiment_run_id", sa.String(length=36), nullable=False),
        sa.Column("step_id", sa.String(length=255), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("uri", sa.Text(), nullable=False),
        sa.Column("format", sa.String(length=64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("feature_columns", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("categorical_columns", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("target_column", sa.String(length=255), nullable=True),
        sa.Column("column_statistics", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("label_statistics", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("source_signal_slugs", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["experiment_run_id"], ["experiment_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("experiment_run_id"),
    )
    op.create_index(op.f("ix_dataset_artifacts_experiment_id"), "dataset_artifacts", ["experiment_id"], unique=False)
    op.create_index(op.f("ix_dataset_artifacts_experiment_run_id"), "dataset_artifacts", ["experiment_run_id"], unique=True)
    op.create_index(op.f("ix_dataset_artifacts_name"), "dataset_artifacts", ["name"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_dataset_artifacts_name"), table_name="dataset_artifacts")
    op.drop_index(op.f("ix_dataset_artifacts_experiment_run_id"), table_name="dataset_artifacts")
    op.drop_index(op.f("ix_dataset_artifacts_experiment_id"), table_name="dataset_artifacts")
    op.drop_table("dataset_artifacts")
