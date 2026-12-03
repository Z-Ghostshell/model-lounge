from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from model_lounge_app.database.connection import Base


class TrainingEnv(Base):
    __tablename__ = "training_envs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    variables: Mapped[list[TrainingEnvVariable]] = relationship(  # noqa: F821
        "TrainingEnvVariable",
        back_populates="training_env",
        cascade="all, delete-orphan",
    )
