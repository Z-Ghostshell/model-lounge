import asyncio
import json

import click

from model_lounge_app.database.connection import get_db_session
from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.database.models.experiment_run import ExperimentRun
from model_lounge_app.engine.executor import Executor
from model_lounge_app.engine.external_job_poller import poll_run


@click.group()
def run() -> None:
    """Experiment run commands."""


@run.command("trigger")
@click.argument("experiment_name")
@click.option("-c", "--context", default="{}", help="JSON context")
@click.option("--training-env", default=None)
@click.option("--load-env", default=None)
@click.option("--target-step-id", default=None)
def trigger(experiment_name: str, context: str, training_env: str | None, load_env: str | None, target_step_id: str | None) -> None:
    """Trigger an experiment run."""
    ctx = json.loads(context)
    with get_db_session() as db:
        experiment = db.query(Experiment).filter(Experiment.name == experiment_name).first()
        if not experiment:
            raise click.ClickException(f"Experiment not found: {experiment_name}")
        executor = Executor(db)
        run_row = executor.create_run(experiment, ctx, target_step_id, training_env, load_env)
        db.commit()
        run_id = run_row.id
        click.echo(f"Run created: {run_id}")
        asyncio.run(executor.execute_run(run_row))
        db.refresh(run_row)
        poll_run(db, run_row)
        click.echo(f"Run finished: {run_row.status}")


@run.command("status")
@click.argument("run_id")
def status(run_id: str) -> None:
    """Show run status."""
    with get_db_session() as db:
        run_row = db.query(ExperimentRun).filter(ExperimentRun.id == run_id).first()
        if not run_row:
            raise click.ClickException(f"Run not found: {run_id}")
        click.echo(f"status: {run_row.status}")
        if run_row.external_job_id:
            click.echo(f"external_job: {run_row.external_job_provider}/{run_row.external_job_id}")
        for se in run_row.step_executions:
            click.echo(f"  {se.step_id} ({se.step_type}): {se.status}")
