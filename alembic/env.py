import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from model_lounge_app.database.connection import Base
from model_lounge_app.database.models import (  # noqa: F401
    Experiment,
    ExperimentEdge,
    ExperimentRun,
    InferenceDeployment,
    LoadEnv,
    LoadEnvVariable,
    ModelArtifact,
    StepExecution,
    TrainingEnv,
    TrainingEnvVariable,
)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    if not url:
        url = os.environ.get("DATABASE_URL")
    if not url:
        raise ValueError("Database URL not found. Set DATABASE_URL env var or sqlalchemy.url in alembic.ini")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url")
    if not url:
        url = os.environ.get("DATABASE_URL")
        if url:
            config.set_main_option("sqlalchemy.url", url)
    if not url:
        raise ValueError("Database URL not found. Set DATABASE_URL env var or sqlalchemy.url in alembic.ini")

    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
