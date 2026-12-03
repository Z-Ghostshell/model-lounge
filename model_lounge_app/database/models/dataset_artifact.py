from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from model_lounge_app.database.connection import Base


class DatasetArtifact(Base):
    __tablename__ = "dataset_artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String(36), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("experiment_runs.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    step_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    uri: Mapped[str] = mapped_column(Text, nullable=False)
    format: Mapped[str] = mapped_column(String(64), nullable=False, default="parquet")
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    feature_columns: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]", default=list)
    categorical_columns: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]", default=list)
    target_column: Mapped[str | None] = mapped_column(String(255), nullable=True)
    column_statistics: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}", default=dict)
    label_statistics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    source_signal_slugs: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]", default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped["ExperimentRun"] = relationship("ExperimentRun", back_populates="dataset_artifact")  # noqa: F821
    experiment: Mapped["Experiment"] = relationship("Experiment")  # noqa: F821
