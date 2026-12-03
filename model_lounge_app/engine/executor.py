"""DAG executor for experiment runs."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from model_lounge_app._vendor.env_context import normalize_env_name
from model_lounge_app.database.enums import RunStatus, StepExecutionStatus
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.database.models.step_execution import StepExecution
from model_lounge_app.engine.cancel import RunCancelled, is_step_cancel_requested
from model_lounge_app.engine.context import RunContext
from model_lounge_app.engine.dag import (
    build_edge_map,
    get_cancel_step_ids,
    get_execution_plan,
    get_parallel_groups,
)
from model_lounge_app.engine.materializer import Materializer
from model_lounge_app.engine.registry import get_registry
from model_lounge_app.run_context import merge_run_context
from model_lounge_app.run_logging import (
    log_run_finished,
    log_run_started,
    log_step_finished,
    log_step_retry,
    log_step_started,
    run_log_scope,
    step_log_scope,
)
from model_lounge_app.schemas.experiment import EdgeDefinition, ExperimentDefinition, StepDefinition
from model_lounge_app.settings import get_settings
from model_lounge_app.training_env_context import resolve_load_env_name, resolve_training_env_name, step_env_scope

logger = logging.getLogger(__name__)


class ExecutionError(Exception):
    pass


_TERMINAL_STEP_STATUSES = frozenset(
    {
        StepExecutionStatus.SUCCESS.value,
        StepExecutionStatus.FAILED.value,
        StepExecutionStatus.SKIPPED.value,
        StepExecutionStatus.CANCELLED.value,
    }
)

_ACTIVE_RUN_STATUSES = frozenset(
    {
        RunStatus.PENDING.value,
        RunStatus.RUNNING.value,
        RunStatus.AWAITING_EXTERNAL.value,
    }
)

_RESTARTABLE_RUN_STATUSES = frozenset(
    {
        RunStatus.CANCELLED.value,
        RunStatus.FAILED.value,
        RunStatus.SUCCESS.value,
    }
)

_RESTARTABLE_STEP_STATUSES = frozenset(
    {
        StepExecutionStatus.CANCELLED.value,
        StepExecutionStatus.FAILED.value,
        StepExecutionStatus.SKIPPED.value,
        StepExecutionStatus.SUCCESS.value,
    }
)


class Executor:
    def __init__(self, db: Session):
        self.db = db
        self.registry = get_registry()
        self.materializer = Materializer()

    def create_run(
        self,
        experiment: Experiment,
        context: dict[str, Any] | None = None,
        target_step_id: str | None = None,
        training_env: str | None = None,
        load_env: str | None = None,
    ) -> ExperimentRun:
        run = ExperimentRun(
            id=str(uuid.uuid4()),
            experiment_id=experiment.id,
            status=RunStatus.PENDING.value,
            context=context or {},
            training_env=normalize_env_name(training_env),
            load_env=normalize_env_name(load_env),
            target_step_id=target_step_id,
        )
        self.db.add(run)
        return run

    def request_cancel(self, run: ExperimentRun, step_id: str) -> None:
        if run.status not in _ACTIVE_RUN_STATUSES:
            raise ExecutionError(f"Run cannot be cancelled in status {run.status}")

        experiment = run.experiment
        definition = self._load_definition(experiment)
        execution_plan = get_execution_plan(definition.nodes, definition.edges, run.target_step_id)
        if step_id not in execution_plan:
            raise ExecutionError(f"Step {step_id} is not part of this run")

        se_map = {se.step_id: se for se in run.step_executions}
        target_se = se_map.get(step_id)
        if not target_se:
            run.cancel_from_step_id = step_id
            run.status = RunStatus.CANCELLED.value
            run.finished_at = datetime.now(UTC)
            self.db.commit()
            return
        if target_se.status in _TERMINAL_STEP_STATUSES:
            raise ExecutionError(f"Step {step_id} is already finished")

        cancel_set = get_cancel_step_ids(definition.nodes, definition.edges, step_id, execution_plan)
        run.cancel_from_step_id = step_id
        now = datetime.now(UTC)

        for se in run.step_executions:
            if se.step_id in cancel_set and se.status in {
                StepExecutionStatus.PENDING.value,
                StepExecutionStatus.RUNNING.value,
            }:
                se.status = StepExecutionStatus.CANCELLED.value
                se.finished_at = now

        if run.status in {RunStatus.RUNNING.value, RunStatus.PENDING.value, RunStatus.AWAITING_EXTERNAL.value}:
            run.status = RunStatus.CANCELLED.value
            run.finished_at = now

        self.db.commit()

    def request_restart(self, run: ExperimentRun, step_id: str) -> None:
        if run.status not in _RESTARTABLE_RUN_STATUSES:
            raise ExecutionError(f"Run cannot be restarted in status {run.status}")

        experiment = run.experiment
        definition = self._load_definition(experiment)
        execution_plan = get_execution_plan(definition.nodes, definition.edges, run.target_step_id)
        if step_id not in execution_plan:
            raise ExecutionError(f"Step {step_id} is not part of this run")

        se_map = {se.step_id: se for se in run.step_executions}
        target_se = se_map.get(step_id)
        if target_se is None:
            raise ExecutionError(f"Step execution for {step_id} not found")
        if target_se.status not in _RESTARTABLE_STEP_STATUSES:
            raise ExecutionError(f"Step {step_id} cannot be restarted from status {target_se.status}")

        restart_set = get_cancel_step_ids(definition.nodes, definition.edges, step_id, execution_plan)

        for sid in execution_plan:
            if sid in restart_set:
                break
            upstream = se_map.get(sid)
            if upstream is None or upstream.status != StepExecutionStatus.SUCCESS.value:
                raise ExecutionError(f"Upstream step {sid} must succeed before restarting {step_id}")

        for se in run.step_executions:
            if se.step_id in restart_set:
                se.status = StepExecutionStatus.PENDING.value
                se.error_message = None
                se.artifact_path = None
                se.duration_ms = None
                se.started_at = None
                se.finished_at = None

        run.cancel_from_step_id = None
        run.status = RunStatus.PENDING.value
        run.finished_at = None
        run.external_job_id = None
        run.external_job_provider = None
        self.db.commit()

    def _step_output_cache_path(self, ctx: RunContext, step_id: str) -> Path:
        settings = get_settings()
        return Path(settings.ARTIFACT_LOCAL_ROOT) / ctx.experiment_id / ctx.run_id / "_outputs" / f"{step_id}.json"

    def _cache_step_output(self, ctx: RunContext, step_id: str, data: dict[str, Any]) -> None:
        if not data:
            return
        path = self._step_output_cache_path(ctx, step_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, default=str))

    def _load_cached_step_output(self, ctx: RunContext, step_id: str) -> dict[str, Any] | None:
        path = self._step_output_cache_path(ctx, step_id)
        if not path.exists():
            return None
        return json.loads(path.read_text())

    def _load_step_output_record(
        self,
        ctx: RunContext,
        se: StepExecution,
    ) -> dict[str, Any] | None:
        cached = self._load_cached_step_output(ctx, se.step_id)
        if cached is not None:
            return cached
        if se.artifact_path:
            return self.materializer.read(se.artifact_path)
        return None

    async def _recover_step_output(
        self,
        ctx: RunContext,
        run: ExperimentRun,
        definition: ExperimentDefinition,
        step_def: StepDefinition,
        incoming_edges: list[EdgeDefinition],
        outputs: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        step_cls = self.registry.get(step_def.type)
        if step_cls is None:
            raise ExecutionError(f"Unknown step type: {step_def.type}")

        step_instance = step_cls()
        resolved_params = ctx.resolve_params(step_def.params)
        step_instance.params = resolved_params

        inputs: dict[str, Any] = {}
        for edge in incoming_edges:
            src_output = outputs.get(edge.source, {})
            if edge.output_key:
                inputs[edge.input_key or edge.output_key] = src_output.get(edge.output_key)
            else:
                inputs.update(src_output)

        training_env_name = resolve_training_env_name(step_def, definition, run_training_env=ctx.training_env)
        load_env_name = resolve_load_env_name(step_def, definition, run_load_env=ctx.load_env)

        with step_env_scope(training_env_name, load_env_name, self.db):
            ctx.step_id = step_def.id
            return await step_instance.execute(ctx, inputs, self.db, run)

    async def _collect_upstream_outputs(
        self,
        ctx: RunContext,
        run: ExperimentRun,
        definition: ExperimentDefinition,
        execution_plan: list[str],
        se_records: dict[str, StepExecution],
        step_map: dict[str, StepDefinition],
        edge_map: dict[str, list[EdgeDefinition]],
    ) -> dict[str, dict[str, Any]]:
        outputs: dict[str, dict[str, Any]] = {}
        for step_id in execution_plan:
            se = se_records[step_id]
            if se.status == StepExecutionStatus.PENDING.value:
                break
            if se.status != StepExecutionStatus.SUCCESS.value:
                continue

            loaded = self._load_step_output_record(ctx, se)
            if loaded is not None:
                outputs[step_id] = loaded
                continue

            outputs[step_id] = await self._recover_step_output(
                ctx=ctx,
                run=run,
                definition=definition,
                step_def=step_map[step_id],
                incoming_edges=edge_map.get(step_id, []),
                outputs=outputs,
            )
            self._cache_step_output(ctx, step_id, outputs[step_id])
        return outputs

    def _cancel_set_for_run(
        self,
        run: ExperimentRun,
        definition: ExperimentDefinition,
        execution_plan: list[str],
    ) -> set[str]:
        if not run.cancel_from_step_id:
            return set()
        return get_cancel_step_ids(
            definition.nodes,
            definition.edges,
            run.cancel_from_step_id,
            execution_plan,
        )

    def _mark_pending_cancelled(
        self,
        se_records: dict[str, StepExecution],
        cancel_set: set[str],
    ) -> None:
        now = datetime.now(UTC)
        for step_id in cancel_set:
            se = se_records.get(step_id)
            if se is None:
                continue
            if se.status == StepExecutionStatus.PENDING.value:
                se.status = StepExecutionStatus.CANCELLED.value
                se.finished_at = now

    def _is_step_cancelled(
        self,
        run: ExperimentRun,
        step_id: str,
        definition: ExperimentDefinition,
        execution_plan: list[str],
    ) -> bool:
        if not run.cancel_from_step_id:
            return False
        cancel_set = get_cancel_step_ids(
            definition.nodes,
            definition.edges,
            run.cancel_from_step_id,
            execution_plan,
        )
        return step_id in cancel_set

    async def execute_run(self, run: ExperimentRun) -> None:
        self.registry.ensure_loaded()
        if run.step_executions:
            await self._resume_run(run)
            return
        await self._execute_new_run(run)

    async def _resume_run(self, run: ExperimentRun) -> None:
        run.status = RunStatus.RUNNING.value
        run.finished_at = None
        self.db.commit()

        experiment = run.experiment
        definition = self._load_definition(experiment)
        execution_plan = get_execution_plan(definition.nodes, definition.edges, run.target_step_id)
        step_map = {n.id: n for n in definition.nodes}
        edge_map = build_edge_map(definition.edges)
        parallel_groups = get_parallel_groups(definition.nodes, definition.edges, execution_plan)
        se_records = {se.step_id: se for se in run.step_executions}

        if not any(se.status == StepExecutionStatus.PENDING.value for se in se_records.values()):
            raise ExecutionError("No pending steps to resume")

        effective_context = merge_run_context(experiment.context_schema, run.context or {})
        ctx = RunContext(
            run_id=run.id,
            experiment_id=experiment.id,
            experiment_name=experiment.name,
            params=effective_context,
            training_env=run.training_env,
            load_env=run.load_env,
        )

        async with run_log_scope(run.id):
            outputs = await self._collect_upstream_outputs(ctx, run, definition, execution_plan, se_records, step_map, edge_map)
            await self._run_step_groups(
                run=run,
                ctx=ctx,
                definition=definition,
                execution_plan=execution_plan,
                step_map=step_map,
                edge_map=edge_map,
                parallel_groups=parallel_groups,
                se_records=se_records,
                outputs=outputs,
            )

    async def _execute_new_run(self, run: ExperimentRun) -> None:
        self.registry.ensure_loaded()

        run.status = RunStatus.RUNNING.value
        run.started_at = datetime.now(UTC)
        self.db.commit()

        experiment = run.experiment
        definition = self._load_definition(experiment)

        async with run_log_scope(run.id):
            log_run_started(experiment.name)

            effective_context = merge_run_context(experiment.context_schema, run.context or {})
            if effective_context != (run.context or {}):
                run.context = effective_context
                self.db.commit()

            ctx = RunContext(
                run_id=run.id,
                experiment_id=experiment.id,
                experiment_name=experiment.name,
                params=effective_context,
                training_env=run.training_env,
                load_env=run.load_env,
            )

            execution_plan = get_execution_plan(definition.nodes, definition.edges, run.target_step_id)
            step_map = {n.id: n for n in definition.nodes}
            edge_map = build_edge_map(definition.edges)
            parallel_groups = get_parallel_groups(definition.nodes, definition.edges, execution_plan)

            se_records: dict[str, StepExecution] = {}
            for step_id in execution_plan:
                step_def = step_map[step_id]
                se = StepExecution(
                    id=str(uuid.uuid4()),
                    run_id=run.id,
                    step_id=step_id,
                    step_type=step_def.type,
                    status=StepExecutionStatus.PENDING.value,
                )
                self.db.add(se)
                se_records[step_id] = se
            self.db.commit()

            self.db.refresh(run)
            if run.cancel_from_step_id:
                cancel_set = self._cancel_set_for_run(run, definition, execution_plan)
                self._mark_pending_cancelled(se_records, cancel_set)
                self.db.commit()
                if all(se.status in _TERMINAL_STEP_STATUSES for se in se_records.values()):
                    run.status = RunStatus.CANCELLED.value
                    run.finished_at = datetime.now(UTC)
                    self.db.commit()
                    log_run_finished(run.status)
                    return

            outputs: dict[str, dict[str, Any]] = {}
            await self._run_step_groups(
                run=run,
                ctx=ctx,
                definition=definition,
                execution_plan=execution_plan,
                step_map=step_map,
                edge_map=edge_map,
                parallel_groups=parallel_groups,
                se_records=se_records,
                outputs=outputs,
            )

    async def _run_step_groups(
        self,
        *,
        run: ExperimentRun,
        ctx: RunContext,
        definition: ExperimentDefinition,
        execution_plan: list[str],
        step_map: dict[str, StepDefinition],
        edge_map: dict[str, list[EdgeDefinition]],
        parallel_groups: list[list[str]],
        se_records: dict[str, StepExecution],
        outputs: dict[str, dict[str, Any]],
    ) -> None:
        failed = False
        cancelled = False
        awaiting_external = False

        for group in parallel_groups:
            self.db.refresh(run)
            cancel_set = self._cancel_set_for_run(run, definition, execution_plan)

            if failed:
                for step_id in group:
                    if se_records[step_id].status == StepExecutionStatus.PENDING.value:
                        se_records[step_id].status = StepExecutionStatus.SKIPPED.value
                self.db.commit()
                continue

            if cancel_set:
                self._mark_pending_cancelled(se_records, cancel_set)
                self.db.commit()

            runnable = [step_id for step_id in group if se_records[step_id].status == StepExecutionStatus.PENDING.value and step_id not in cancel_set]
            if not runnable:
                if cancel_set:
                    cancelled = True
                continue

            tasks = []
            for step_id in runnable:
                tasks.append(
                    self._execute_step(
                        ctx=ctx,
                        run=run,
                        definition=definition,
                        execution_plan=execution_plan,
                        step_def=step_map[step_id],
                        se=se_records[step_id],
                        incoming_edges=edge_map.get(step_id, []),
                        outputs=outputs,
                    )
                )

            results = await asyncio.gather(*tasks, return_exceptions=True)

            for step_id, result in zip(runnable, results, strict=False):
                if isinstance(result, RunCancelled):
                    cancelled = True
                elif isinstance(result, Exception):
                    se = se_records[step_id]
                    se.status = StepExecutionStatus.FAILED.value
                    se.error_message = str(result)
                    se.finished_at = datetime.now(UTC)
                    failed = True
                    logger.error("Step %s failed: %s", step_id, result)
                else:
                    outputs[step_id] = result or {}
                    if result and result.get("awaiting_external"):
                        awaiting_external = True

            self.db.commit()

        if failed:
            run.status = RunStatus.FAILED.value
        elif cancelled or run.cancel_from_step_id:
            run.status = RunStatus.CANCELLED.value
        elif awaiting_external or run.external_job_id:
            run.status = RunStatus.AWAITING_EXTERNAL.value
        else:
            run.status = RunStatus.SUCCESS.value
        run.finished_at = datetime.now(UTC)
        self.db.commit()
        log_run_finished(run.status)

    async def _await_step_execute(
        self,
        step_instance: Any,
        ctx: RunContext,
        inputs: dict[str, Any],
        run: ExperimentRun,
        step_id: str,
    ) -> dict[str, Any]:
        task = asyncio.create_task(step_instance.execute(ctx, inputs, self.db, run))
        while not task.done():
            done, _ = await asyncio.wait({task}, timeout=0.5, return_when=asyncio.FIRST_COMPLETED)
            if not done and is_step_cancel_requested(run.id, step_id):
                raise RunCancelled()
        return task.result()

    async def _execute_step(
        self,
        ctx: RunContext,
        run: ExperimentRun,
        definition: ExperimentDefinition,
        execution_plan: list[str],
        step_def: StepDefinition,
        se: StepExecution,
        incoming_edges: list[EdgeDefinition],
        outputs: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        with step_log_scope(step_def.id):
            ctx.step_id = step_def.id
            self.db.refresh(run)
            if self._is_step_cancelled(run, step_def.id, definition, execution_plan):
                se.status = StepExecutionStatus.CANCELLED.value
                se.finished_at = datetime.now(UTC)
                self.db.commit()
                log_step_finished(step_def.id, 0, se.status)
                raise RunCancelled()

            se.status = StepExecutionStatus.RUNNING.value
            se.started_at = datetime.now(UTC)
            self.db.commit()
            log_step_started(step_def.id, step_def.type)

            step_cls = self.registry.get(step_def.type)
            if step_cls is None:
                raise ExecutionError(f"Unknown step type: {step_def.type}")

            step_instance = step_cls()
            resolved_params = ctx.resolve_params(step_def.params)
            step_instance.params = resolved_params

            inputs: dict[str, Any] = {}
            for edge in incoming_edges:
                src_output = outputs.get(edge.source, {})
                if edge.output_key:
                    inputs[edge.input_key or edge.output_key] = src_output.get(edge.output_key)
                else:
                    inputs.update(src_output)

            start_ms = time.monotonic_ns() // 1_000_000
            last_error: Exception | None = None
            max_retries = step_def.max_retries
            retry_delay = step_def.retry_delay_seconds

            training_env_name = resolve_training_env_name(step_def, definition, run_training_env=ctx.training_env)
            load_env_name = resolve_load_env_name(step_def, definition, run_load_env=ctx.load_env)

            for attempt in range(max_retries + 1):
                self.db.refresh(run)
                if self._is_step_cancelled(run, step_def.id, definition, execution_plan):
                    se.status = StepExecutionStatus.CANCELLED.value
                    se.finished_at = datetime.now(UTC)
                    se.duration_ms = (time.monotonic_ns() // 1_000_000) - start_ms
                    self.db.commit()
                    log_step_finished(step_def.id, se.duration_ms, se.status)
                    raise RunCancelled()
                try:
                    with step_env_scope(training_env_name, load_env_name, self.db):
                        result = await self._await_step_execute(
                            step_instance,
                            ctx,
                            inputs,
                            run,
                            step_def.id,
                        )
                    last_error = None
                    break
                except RunCancelled:
                    raise
                except Exception as e:
                    last_error = e
                    if attempt < max_retries:
                        log_step_retry(
                            step_def.id,
                            attempt + 1,
                            max_retries + 1,
                            str(e),
                            retry_delay,
                        )
                        logger.warning(
                            "Step %s attempt %d/%d failed: %s. Retrying in %.1fs...",
                            step_def.id,
                            attempt + 1,
                            max_retries + 1,
                            e,
                            retry_delay,
                        )
                        await asyncio.sleep(retry_delay)
                        retry_delay *= 2

            if last_error is not None:
                se.status = StepExecutionStatus.FAILED.value
                se.error_message = str(last_error)
                se.finished_at = datetime.now(UTC)
                se.duration_ms = (time.monotonic_ns() // 1_000_000) - start_ms
                self.db.commit()
                log_step_finished(step_def.id, se.duration_ms, se.status)
                raise last_error

            self.db.refresh(run)
            if self._is_step_cancelled(run, step_def.id, definition, execution_plan):
                se.status = StepExecutionStatus.CANCELLED.value
                se.finished_at = datetime.now(UTC)
                se.duration_ms = (time.monotonic_ns() // 1_000_000) - start_ms
                self.db.commit()
                log_step_finished(step_def.id, se.duration_ms, se.status)
                raise RunCancelled()

            se.duration_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            se.status = StepExecutionStatus.SUCCESS.value
            se.finished_at = datetime.now(UTC)

            if step_def.materialize and result:
                artifact_path = self.materializer.write(
                    experiment_id=ctx.experiment_id,
                    run_id=ctx.run_id,
                    step_id=step_def.id,
                    data=result,
                )
                se.artifact_path = artifact_path

            if result:
                if result.get("external_job_id"):
                    run.external_job_id = str(result["external_job_id"])
                if result.get("external_job_provider"):
                    run.external_job_provider = str(result["external_job_provider"])

            self.db.commit()
            log_step_finished(step_def.id, se.duration_ms, se.status)
            self._cache_step_output(ctx, step_def.id, result or {})
            return result or {}

    def _load_definition(self, experiment: Experiment) -> ExperimentDefinition:
        raw = experiment.definition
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
        return ExperimentDefinition(
            name=experiment.name,
            description=experiment.description,
            default_training_env=raw.get("default_training_env"),
            default_load_env=raw.get("default_load_env"),
            nodes=nodes,
            edges=edges,
        )
