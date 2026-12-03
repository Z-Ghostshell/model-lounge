from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from model_lounge_app.database.connection import Base


class TrainingEnvVariable(Base):
    __tablename__ = "training_env_variables"
    __table_args__ = (UniqueConstraint("training_env_id", "key", name="uq_training_env_variable_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    training_env_id: Mapped[str] = mapped_column(String(36), ForeignKey("training_envs.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    training_env: Mapped["TrainingEnv"] = relationship("TrainingEnv", back_populates="variables")  # noqa: F821
