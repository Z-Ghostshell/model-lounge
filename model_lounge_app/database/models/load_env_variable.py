from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from model_lounge_app.database.connection import Base


class LoadEnvVariable(Base):
    __tablename__ = "load_env_variables"
    __table_args__ = (UniqueConstraint("load_env_id", "key", name="uq_load_env_variable_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    load_env_id: Mapped[str] = mapped_column(String(36), ForeignKey("load_envs.id", ondelete="CASCADE"), nullable=False, index=True)
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    load_env: Mapped["LoadEnv"] = relationship("LoadEnv", back_populates="variables")  # noqa: F821
