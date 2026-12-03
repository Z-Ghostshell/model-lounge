from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from model_lounge_app.database.connection import Base


class ModelArtifact(Base):
    __tablename__ = "model_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String(36), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("experiment_runs.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False, default="1")
    uri: Mapped[str] = mapped_column(Text, nullable=False)
    format: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    source_signal_slugs: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]", default=list)
    training_env: Mapped[str | None] = mapped_column(String(255), nullable=True)
    load_env: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped["ExperimentRun"] = relationship("ExperimentRun", back_populates="model_artifact")  # noqa: F821
    experiment: Mapped["Experiment"] = relationship("Experiment")  # noqa: F821
    deployments: Mapped[list["InferenceDeployment"]] = relationship(  # noqa: F821
        "InferenceDeployment", back_populates="model_artifact", cascade="all, delete-orphan"
    )
