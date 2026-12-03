"""Resolve effective training/load env for a run (dashboard diagnostics)."""

from __future__ import annotations

import os

from sqlalchemy.orm import Session

from model_lounge_app.config_keys import LOAD_ENV_KEYS, SECRET_KEYS, TRAINING_ENV_KEYS
from model_lounge_app.config_resolver import mask_secret
from model_lounge_app.crud import load_env as load_env_crud
from model_lounge_app.crud import training_env as training_env_crud
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.engine.executor import Executor
from model_lounge_app.schemas.experiment import ExperimentDefinition, StepDefinition
from model_lounge_app.schemas.run_environment import (
    RunEnvironmentResponse,
    RunEnvironmentVariable,
    RunStepEnvironment,
)
from model_lounge_app.training_env_context import resolve_load_env_name, resolve_training_env_name


def _host_fallback(key: str) -> str:
    return (os.getenv(key) or "").strip()


def _variable_view(key: str, profile_value: str) -> RunEnvironmentVariable:
    is_secret = key in SECRET_KEYS
    effective = profile_value.strip() or _host_fallback(key)
    configured = bool(effective)
    if is_secret:
        return RunEnvironmentVariable(
            key=key,
            configured=configured,
            is_secret=True,
            value=None,
            value_masked=mask_secret(effective) if configured else None,
            source="profile" if profile_value.strip() else ("host" if configured else None),
        )
    return RunEnvironmentVariable(
        key=key,
        configured=configured,
        is_secret=False,
        value=effective or None,
        value_masked=None,
        source="profile" if profile_value.strip() else ("host" if configured else None),
    )


def _warnings_for_profile(
    profile_kind: str,
    profile_name: str | None,
    profile_exists: bool,
    vars_by_key: dict[str, str],
) -> list[str]:
    warnings: list[str] = []
    if not profile_name:
        warnings.append(f"No {profile_kind} profile is bound (set default on experiment, run, or step).")
        return warnings
    if not profile_exists:
        warnings.append(f'Profile "{profile_name}" does not exist. Create it under {profile_kind.replace("_", " ").title()}s.')
        return warnings
    if not any(v.strip() for v in vars_by_key.values()):
        warnings.append(f'Profile "{profile_name}" has no configured variables.')
    return warnings


def _build_step_env(
    step_id: str,
    step_type: str,
    execution_status: str,
    step_def: StepDefinition | None,
    definition: ExperimentDefinition,
    run: ExperimentRun,
    db: Session,
) -> RunStepEnvironment:
    training_name = resolve_training_env_name(step_def, definition, run_training_env=run.training_env) if step_def else None
    load_name = resolve_load_env_name(step_def, definition, run_load_env=run.load_env) if step_def else None

    training_profile = training_env_crud.get_by_name_with_variables(db, training_name) if training_name else None
    load_profile = load_env_crud.get_by_name_with_variables(db, load_name) if load_name else None

    training_vars = {v.key: v.value for v in training_profile.variables} if training_profile else {}
    load_vars = {v.key: v.value for v in load_profile.variables} if load_profile else {}

    warnings = _warnings_for_profile("training_env", training_name, training_profile is not None, training_vars)
    warnings.extend(_warnings_for_profile("load_env", load_name, load_profile is not None, load_vars))

    return RunStepEnvironment(
        step_id=step_id,
        step_type=step_type,
        execution_status=execution_status,
        training_env_name=training_name,
        load_env_name=load_name,
        training_env_exists=training_profile is not None,
        load_env_exists=load_profile is not None,
        training_variables=[_variable_view(k, training_vars.get(k, "")) for k in TRAINING_ENV_KEYS],
        load_variables=[_variable_view(k, load_vars.get(k, "")) for k in LOAD_ENV_KEYS],
        warnings=warnings,
    )


def build_step_environment(
    run: ExperimentRun,
    step_id: str,
    db: Session,
) -> RunStepEnvironment | None:
    """Build environment diagnostics for a single step within a run."""
    experiment = run.experiment
    definition = Executor(db)._load_definition(experiment)
    step_map = {n.id: n for n in definition.nodes}

    se = next((s for s in run.step_executions if s.step_id == step_id), None)
    if se is None:
        return None

    return _build_step_env(
        step_id=se.step_id,
        step_type=se.step_type,
        execution_status=se.status,
        step_def=step_map.get(se.step_id),
        definition=definition,
        run=run,
        db=db,
    )


def build_run_environment(run: ExperimentRun, db: Session) -> RunEnvironmentResponse:
    experiment = run.experiment
    definition = Executor(db)._load_definition(experiment)
    step_map = {n.id: n for n in definition.nodes}

    steps_out: list[RunStepEnvironment] = []
    for se in sorted(run.step_executions, key=lambda x: x.step_id):
        steps_out.append(
            _build_step_env(
                step_id=se.step_id,
                step_type=se.step_type,
                execution_status=se.status,
                step_def=step_map.get(se.step_id),
                definition=definition,
                run=run,
                db=db,
            )
        )

    return RunEnvironmentResponse(
        experiment_id=run.experiment_id,
        experiment_name=experiment.name if experiment else None,
        default_training_env=definition.default_training_env,
        default_load_env=definition.default_load_env,
        run_training_env=run.training_env,
        run_load_env=run.load_env,
        steps=steps_out,
    )
