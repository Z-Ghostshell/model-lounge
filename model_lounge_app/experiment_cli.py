from pathlib import Path

import click

from model_lounge_app.engine.parser import validate_experiment_definition
from model_lounge_app.experiment_load import collect_yaml_paths, load_yaml_paths


@click.group()
def experiment() -> None:
    """Experiment definition commands."""


@experiment.command("validate")
@click.argument("path", type=click.Path(exists=True, path_type=Path))
def validate(path: Path) -> None:
    """Validate an experiment YAML file."""
    import yaml

    with path.open() as f:
        raw = yaml.safe_load(f)
    errors = validate_experiment_definition(raw or {})
    if errors:
        for err in errors:
            click.echo(f"ERROR: {err}", err=True)
        raise SystemExit(1)
    click.echo(f"Valid: {path}")


@experiment.command("load")
@click.argument("path", type=click.Path(exists=True, file_okay=True, dir_okay=True))
@click.option("--update", "-u", is_flag=True, help="Replace existing experiments by name")
@click.option(
    "--confirm",
    is_flag=True,
    help="When PATH is a directory, load every YAML without prompting (default: confirm each file).",
)
def load(path: str, update: bool, confirm: bool) -> None:
    """Load experiment YAML file(s) into the database.

    PATH may be a single .yaml file or a directory tree of .yaml / .yml files.
    For a directory, each file is prompted unless --confirm is set.
    """
    root = Path(path)
    yaml_paths = collect_yaml_paths(root)

    if len(yaml_paths) == 1 and root.is_file():
        from model_lounge_app.database.connection import get_db_session
        from model_lounge_app.experiment_load import load_yaml_file

        with get_db_session() as db:
            result = load_yaml_file(db, yaml_paths[0], update=update, confirm=True)
            if result in ("skipped", "failed"):
                raise SystemExit(1)
        return

    if len(yaml_paths) > 1 or root.is_dir():
        click.echo(f"Found {len(yaml_paths)} experiment file(s) in {root}")
        if not confirm:
            click.echo("Confirm each file (or pass --confirm to load all without prompting).")

    code = load_yaml_paths(yaml_paths, update=update, confirm=confirm)
    raise SystemExit(code)


@experiment.command("list")
def list_experiments() -> None:
    """List experiments in the database."""
    from model_lounge_app.database.connection import get_db_session
    from model_lounge_app.database.models.experiment import Experiment

    with get_db_session() as db:
        rows = db.query(Experiment).order_by(Experiment.name).all()
        for row in rows:
            enabled = "enabled" if row.enabled else "disabled"
            click.echo(f"{row.name} ({enabled}) — {row.id}")
