from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from model_lounge_app.database.connection import Base
from model_lounge_app.database.enums import RunStatus


class ExperimentRun(Base):
    __tablename__ = "experiment_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String(36), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default=RunStatus.PENDING.value, nullable=False)
    context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    training_env: Mapped[str | None] = mapped_column(String(255), nullable=True)
    load_env: Mapped[str | None] = mapped_column(String(255), nullable=True)
    target_step_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cancel_from_step_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_job_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    external_job_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    experiment: Mapped["Experiment"] = relationship("Experiment", back_populates="runs")  # noqa: F821
    step_executions: Mapped[list["StepExecution"]] = relationship("StepExecution", back_populates="run", cascade="all, delete-orphan")  # noqa: F821
    log_lines: Mapped[list["RunLogLine"]] = relationship("RunLogLine", back_populates="run", cascade="all, delete-orphan")  # noqa: F821
    model_artifact: Mapped["ModelArtifact | None"] = relationship("ModelArtifact", back_populates="run", uselist=False, cascade="all, delete-orphan")  # noqa: F821
    dataset_artifact: Mapped["DatasetArtifact | None"] = relationship(  # noqa: F821
        "DatasetArtifact", back_populates="run", uselist=False, cascade="all, delete-orphan"
    )
