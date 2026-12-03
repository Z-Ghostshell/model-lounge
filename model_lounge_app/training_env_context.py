"""Training and load env profile scopes."""

from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager
from typing import TYPE_CHECKING

from model_lounge_app._vendor.env_context import env_overlay_scope, normalize_env_name
from model_lounge_app.config_keys import LOAD_ENV_KEYS, TRAINING_ENV_KEYS
from model_lounge_app.crud import load_env as load_env_crud
from model_lounge_app.crud import training_env as training_env_crud
from model_lounge_app.schemas.experiment import ExperimentDefinition, StepDefinition

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def resolve_training_env_name(
    step_def: StepDefinition,
    experiment_def: ExperimentDefinition,
    *,
    run_training_env: str | None = None,
) -> str | None:
    raw = step_def.training_env or run_training_env or experiment_def.default_training_env
    return normalize_env_name(raw)


def resolve_load_env_name(
    step_def: StepDefinition,
    experiment_def: ExperimentDefinition,
    *,
    run_load_env: str | None = None,
) -> str | None:
    raw = step_def.load_env or run_load_env or experiment_def.default_load_env
    return normalize_env_name(raw)


def _load_training_vars(name: str, db: Session) -> dict[str, str] | None:
    profile = training_env_crud.get_by_name_with_variables(db, name)
    if profile is None:
        logger.debug("training_env profile %r not found; skipping", name)
        return None
    vars_map = {v.key: v.value for v in profile.variables if v.value.strip()}
    return vars_map or None


def _load_load_vars(name: str, db: Session) -> dict[str, str] | None:
    profile = load_env_crud.get_by_name_with_variables(db, name)
    if profile is None:
        logger.debug("load_env profile %r not found; skipping", name)
        return None
    vars_map = {v.key: v.value for v in profile.variables if v.value.strip()}
    return vars_map or None


@contextmanager
def training_env_scope(name: str | None, db: Session) -> Generator[None, None, None]:
    profile_name = normalize_env_name(name)
    if not profile_name:
        yield
        return

    vars_map = _load_training_vars(profile_name, db)
    if not vars_map:
        yield
        return

    allowlisted = {k: v for k, v in vars_map.items() if k in TRAINING_ENV_KEYS and v.strip()}
    if not allowlisted:
        yield
        return

    with env_overlay_scope(allowlisted, name=profile_name):
        yield


@contextmanager
def load_env_scope(name: str | None, db: Session) -> Generator[None, None, None]:
    profile_name = normalize_env_name(name)
    if not profile_name:
        yield
        return

    vars_map = _load_load_vars(profile_name, db)
    if not vars_map:
        yield
        return

    allowlisted = {k: v for k, v in vars_map.items() if k in LOAD_ENV_KEYS and v.strip()}
    if not allowlisted:
        yield
        return

    with env_overlay_scope(allowlisted, name=profile_name):
        yield


@contextmanager
def step_env_scope(
    training_env: str | None,
    load_env: str | None,
    db: Session,
) -> Generator[None, None, None]:
    with training_env_scope(training_env, db):
        with load_env_scope(load_env, db):
            yield
