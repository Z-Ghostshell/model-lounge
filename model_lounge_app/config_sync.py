"""Load mounted experiment YAML into Postgres on startup."""

from __future__ import annotations

import logging
from pathlib import Path

import click
from sqlalchemy.orm import Session

from model_lounge_app.experiment_load import collect_yaml_paths, load_yaml_content

logger = logging.getLogger(__name__)


class ConfigSyncError(RuntimeError):
    """Raised when startup config sync fails."""


def _load_experiments(db: Session, config_dir: Path) -> tuple[int, int]:
    loaded = 0
    failed = 0
    for yaml_path in collect_yaml_paths(config_dir):
        result = load_yaml_content(db, str(yaml_path), yaml_path.read_text(encoding="utf-8"), update=True)
        if result in ("created", "updated"):
            db.commit()
            loaded += 1
            logger.info("Auto-loaded experiment YAML %s (%s)", yaml_path.name, result)
        elif result == "failed":
            db.rollback()
            failed += 1
            raise ConfigSyncError(f"failed to load experiment YAML: {yaml_path.name}")
    return loaded, failed


def sync_experiments_from_dir(config_dir: Path) -> int:
    """Upsert experiment definitions from a mounted directory. Returns count loaded."""
    if not config_dir.exists():
        logger.info("Experiments config dir missing; skipping auto-load: %s", config_dir)
        return 0

    try:
        yaml_paths = collect_yaml_paths(config_dir)
    except click.ClickException:
        logger.info("No experiment YAML under %s; skipping auto-load", config_dir)
        return 0

    if not yaml_paths:
        return 0

    from model_lounge_app.database.connection import get_db_session

    with get_db_session() as db:
        loaded, _ = _load_experiments(db, config_dir)
    return loaded
