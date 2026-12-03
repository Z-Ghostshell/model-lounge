"""Run/step cancellation helpers safe across threads."""

from __future__ import annotations

from model_lounge_app.database.connection import get_db_session
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.engine.dag import get_cancel_step_ids, get_execution_plan
from model_lounge_app.schemas.experiment import EdgeDefinition, StepDefinition


class RunCancelled(Exception):
    pass


def _load_definition(raw: dict) -> tuple[list[StepDefinition], list[EdgeDefinition]]:
    nodes = [
        StepDefinition(
            id=n["id"],
            type=n["type"],
            params=n.get("params", {}),
            materialize=n.get("materialize", False),
            max_retries=n.get("max_retries", 0),
            retry_delay_seconds=n.get("retry_delay_seconds", 5.0),
            training_env=n.get("training_env"),
            load_env=n.get("load_env"),
        )
        for n in raw.get("nodes", [])
    ]
    edges = [
        EdgeDefinition(
            **{
                "from": e["from"],
                "to": e["to"],
                "output_key": e.get("output_key"),
                "input_key": e.get("input_key"),
            }
        )
        for e in raw.get("edges", [])
    ]
    return nodes, edges


def is_step_cancel_requested(run_id: str, step_id: str) -> bool:
    with get_db_session() as db:
        run = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
        if run is None or not run.cancel_from_step_id:
            return False
        nodes, edges = _load_definition(run.experiment.definition)
        execution_plan = get_execution_plan(nodes, edges, run.target_step_id)
        cancel_set = get_cancel_step_ids(nodes, edges, run.cancel_from_step_id, execution_plan)
        return step_id in cancel_set
