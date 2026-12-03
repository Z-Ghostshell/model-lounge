"""inference deployments

Revision ID: 20260615100000
Revises: ml_cancel_step
Create Date: 2026-06-15 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260615100000"
down_revision: str | None = "ml_cancel_step"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inference_deployments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("model_artifact_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("replicas", sa.Integer(), nullable=False),
        sa.Column("driver", sa.String(length=32), nullable=False),
        sa.Column("k8s_deployment_name", sa.String(length=253), nullable=True),
        sa.Column("k8s_service_name", sa.String(length=253), nullable=True),
        sa.Column("endpoint_url", sa.Text(), nullable=True),
        sa.Column("container_port", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("route_weights", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["model_artifact_id"], ["model_artifacts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_artifact_id", name="uq_inference_deployments_artifact"),
    )
    op.create_index(op.f("ix_inference_deployments_model_artifact_id"), "inference_deployments", ["model_artifact_id"])
    op.create_index(op.f("ix_inference_deployments_name"), "inference_deployments", ["name"])
    op.create_index(op.f("ix_inference_deployments_status"), "inference_deployments", ["status"])
    op.create_index(op.f("ix_inference_deployments_active"), "inference_deployments", ["active"])


def downgrade() -> None:
    op.drop_index(op.f("ix_inference_deployments_active"), table_name="inference_deployments")
    op.drop_index(op.f("ix_inference_deployments_status"), table_name="inference_deployments")
    op.drop_index(op.f("ix_inference_deployments_name"), table_name="inference_deployments")
    op.drop_index(op.f("ix_inference_deployments_model_artifact_id"), table_name="inference_deployments")
    op.drop_table("inference_deployments")
