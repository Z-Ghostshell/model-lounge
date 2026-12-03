from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from model_lounge_app.database.connection import Base


class InferenceDeployment(Base):
    __tablename__ = "inference_deployments"
    __table_args__ = (UniqueConstraint("model_artifact_id", name="uq_inference_deployments_artifact"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    model_artifact_id: Mapped[str] = mapped_column(String(36), ForeignKey("model_artifacts.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    replicas: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    driver: Mapped[str] = mapped_column(String(32), nullable=False, default="local")
    k8s_deployment_name: Mapped[str | None] = mapped_column(String(253), nullable=True)
    k8s_service_name: Mapped[str | None] = mapped_column(String(253), nullable=True)
    endpoint_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    container_port: Mapped[int] = mapped_column(Integer, nullable=False, default=9000)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    route_weights: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Declared dependencies on other deployments, e.g.
    # [{"role": "rate_base", "target_deployment": "weather_temp_lgbm"}].
    dependencies: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    model_artifact: Mapped["ModelArtifact"] = relationship("ModelArtifact", back_populates="deployments")  # noqa: F821
