from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from model_lounge_app.database.connection import Base


class ExperimentEdge(Base):
    __tablename__ = "experiment_edges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String(36), ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True)
    source_step_id: Mapped[str] = mapped_column(String(255), nullable=False)
    target_step_id: Mapped[str] = mapped_column(String(255), nullable=False)
    output_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    input_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    experiment: Mapped["Experiment"] = relationship("Experiment", back_populates="edges")  # noqa: F821
