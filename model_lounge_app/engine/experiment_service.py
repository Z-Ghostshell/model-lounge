"""Experiment CRUD operations."""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy.orm import Session

from model_lounge_app.database.models.edge import ExperimentEdge
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.schemas.experiment import ContextFieldSchema, ExperimentDefinition, StepDefinition


class ExperimentAlreadyExistsError(Exception):
    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(name)


def load_experiment(
    db: Session,
    definition: ExperimentDefinition,
    *,
    update: bool = False,
) -> tuple[Experiment, Literal["created", "updated"]]:
    existing = db.query(Experiment).filter(Experiment.name == definition.name).first()
    if existing and not update:
        raise ExperimentAlreadyExistsError(definition.name)
    created = existing is None
    experiment = create_or_update_experiment(db, definition)
    return experiment, "created" if created else "updated"


def create_or_update_experiment(db: Session, definition: ExperimentDefinition) -> Experiment:
    existing = db.query(Experiment).filter(Experiment.name == definition.name).first()
    raw_def = _definition_to_dict(definition)

    if existing:
        existing.description = definition.description
        existing.definition = raw_def
        existing.context_schema = _context_schema_to_db(definition.context_schema)
        if definition.groups is not None:
            existing.groups = definition.groups

        db.query(ExperimentEdge).filter(ExperimentEdge.experiment_id == existing.id).delete()
        for edge_def in definition.edges:
            edge = ExperimentEdge(
                id=str(uuid.uuid4()),
                experiment_id=existing.id,
                source_step_id=edge_def.source,
                target_step_id=edge_def.target,
                output_key=edge_def.output_key,
                input_key=edge_def.input_key,
            )
            db.add(edge)
        return existing

    experiment = Experiment(
        id=str(uuid.uuid4()),
        name=definition.name,
        description=definition.description,
        definition=raw_def,
        enabled=True,
        context_schema=_context_schema_to_db(definition.context_schema),
        groups=definition.groups if definition.groups is not None else [],
    )
    db.add(experiment)

    for edge_def in definition.edges:
        edge = ExperimentEdge(
            id=str(uuid.uuid4()),
            experiment_id=experiment.id,
            source_step_id=edge_def.source,
            target_step_id=edge_def.target,
            output_key=edge_def.output_key,
            input_key=edge_def.input_key,
        )
        db.add(edge)

    return experiment


def _context_schema_to_db(schema: dict[str, ContextFieldSchema | dict]) -> dict | None:
    if not schema:
        return None
    out: dict[str, dict] = {}
    for key, value in schema.items():
        if isinstance(value, dict):
            out[key] = value
        else:
            out[key] = value.model_dump()
    return out


def _step_to_dict(step: StepDefinition) -> dict:
    raw: dict = {
        "id": step.id,
        "type": step.type,
        "params": step.params,
        "materialize": step.materialize,
        "max_retries": step.max_retries,
        "retry_delay_seconds": step.retry_delay_seconds,
    }
    if step.training_env is not None:
        raw["training_env"] = step.training_env
    if step.load_env is not None:
        raw["load_env"] = step.load_env
    return raw


def _definition_to_dict(definition: ExperimentDefinition) -> dict:
    raw: dict = {
        "name": definition.name,
        "description": definition.description,
        "nodes": [_step_to_dict(n) for n in definition.nodes],
        "edges": [
            {
                "from": e.source,
                "to": e.target,
                "output_key": e.output_key,
                "input_key": e.input_key,
            }
            for e in definition.edges
        ],
    }
    if definition.default_training_env is not None:
        raw["default_training_env"] = definition.default_training_env
    if definition.default_load_env is not None:
        raw["default_load_env"] = definition.default_load_env
    if definition.groups is not None:
        raw["groups"] = definition.groups
    return raw
