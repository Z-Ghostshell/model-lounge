import time

import click

from model_lounge_app.database.connection import get_db_session
from model_lounge_app.engine.external_job_poller import poll_awaiting_runs
from model_lounge_app.settings import get_settings


@click.group()
def poller() -> None:
    """External job poller commands."""


@poller.command("start")
@click.option("--interval", default=None, type=int, help="Poll interval in seconds")
def start(interval: int | None) -> None:
    """Poll awaiting external training jobs and reconcile deployments until interrupted."""
    settings = get_settings()
    poll_interval = interval or settings.EXTERNAL_JOB_POLL_INTERVAL_SECONDS
    click.echo(f"Polling every {poll_interval}s (Ctrl+C to stop)")
    try:
        while True:
            with get_db_session() as db:
                from model_lounge_app.serving.deployments import reconcile_deployments

                runs_changed = poll_awaiting_runs(db)
                deployments_changed = reconcile_deployments(db, settings)
            if runs_changed:
                click.echo(f"Updated {runs_changed} run(s)")
            if deployments_changed:
                click.echo(f"Reconciled {deployments_changed} deployment(s)")
            time.sleep(poll_interval)
    except KeyboardInterrupt:
        click.echo("Stopped")
