"""Load experiment YAML file(s) into the database."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import click
import yaml
from sqlalchemy.orm import Session

from model_lounge_app.database.models.experiment import Experiment
from model_lounge_app.engine.experiment_service import ExperimentAlreadyExistsError, load_experiment
from model_lounge_app.engine.parser import parse_experiment_yaml, validate_experiment_definition
from model_lounge_app.schemas.experiment import ExperimentDefinition


def collect_yaml_paths(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise click.ClickException(f"Not a file or directory: {path}")
    files = sorted(path.glob("**/*.yaml")) + sorted(path.glob("**/*.yml"))
    if not files:
        raise click.ClickException(f"No .yaml or .yml files under {path}")
    return files


def _read_definitions_from_content(content: str) -> tuple[list[ExperimentDefinition], list[str]]:
    raw = yaml.safe_load(content)
    if not raw:
        return [], ["Empty YAML file"]

    definitions: list[ExperimentDefinition] = []
    errors: list[str] = []
    item_errors = validate_experiment_definition(raw)
    if item_errors:
        errors.extend(item_errors)
    else:
        definitions.append(parse_experiment_yaml(raw))
    return definitions, errors


def _read_definitions(path: Path) -> tuple[list[ExperimentDefinition], list[str]]:
    return _read_definitions_from_content(path.read_text(encoding="utf-8"))


def experiment_exists(db: Session, name: str) -> bool:
    return db.query(Experiment.id).filter(Experiment.name == name).first() is not None


def preview_yaml_content(
    db: Session,
    path: str,
    content: str,
    *,
    update: bool,
) -> dict:
    """Preview one YAML file without writing."""
    try:
        definitions, errors = _read_definitions_from_content(content)
    except Exception as exc:
        return {
            "path": path,
            "experiment_names": [],
            "action": "error",
            "errors": [f"Failed to read YAML: {exc}"],
        }

    if errors:
        return {"path": path, "experiment_names": [], "action": "error", "errors": errors}

    if not definitions:
        return {
            "path": path,
            "experiment_names": [],
            "action": "error",
            "errors": ["No valid experiment definitions"],
        }

    names = [d.name for d in definitions]
    any_exists = any(experiment_exists(db, name) for name in names)
    if any_exists and not update:
        action = "skip"
    elif any_exists:
        action = "update"
    else:
        action = "create"
    return {"path": path, "experiment_names": names, "action": action, "errors": []}


def load_yaml_content(
    db: Session,
    path: str,
    content: str,
    *,
    update: bool,
) -> Literal["created", "updated", "skipped", "failed"]:
    """Load one YAML file from in-memory content. Caller handles commit."""
    label = Path(path).name
    try:
        definitions, errors = _read_definitions_from_content(content)
    except Exception as exc:
        click.echo(f"  ERROR: {label}: failed to read YAML: {exc}", err=True)
        return "failed"

    if errors:
        click.echo(f"  ERROR: {label}:", err=True)
        for err in errors:
            click.echo(f"    {err}", err=True)
        return "failed"

    if not definitions:
        click.echo(f"  ERROR: {label}: no valid experiment definitions", err=True)
        return "failed"

    names = [d.name for d in definitions]
    any_exists = any(experiment_exists(db, name) for name in names)
    if any_exists and not update:
        click.echo(
            f"  SKIP: {label} — experiment(s) already exist: {', '.join(names)} (use --update to replace).",
            err=True,
        )
        return "skipped"

    last_action: Literal["created", "updated"] = "created"
    try:
        for definition in definitions:
            _experiment, last_action = load_experiment(db, definition, update=update)
    except ExperimentAlreadyExistsError as exc:
        click.echo(f"  ERROR: {label} — experiment '{exc.name}' already exists. Use --update.", err=True)
        return "failed"

    click.echo(f"  {label}: experiment(s) {', '.join(names)} {last_action}")
    return last_action


def load_yaml_file(
    db: Session,
    path: Path,
    *,
    update: bool,
    confirm: bool,
) -> Literal["created", "updated", "skipped", "failed"]:
    try:
        definitions, errors = _read_definitions(path)
    except Exception as exc:
        click.echo(f"  ERROR: {path}: failed to read YAML: {exc}", err=True)
        return "failed"

    if errors:
        click.echo(f"  ERROR: {path}:", err=True)
        for err in errors:
            click.echo(f"    {err}", err=True)
        return "failed"

    if not definitions:
        click.echo(f"  ERROR: {path}: no valid experiment definitions", err=True)
        return "failed"

    names = [d.name for d in definitions]
    any_exists = any(experiment_exists(db, name) for name in names)
    if any_exists and not update:
        click.echo(
            f"  SKIP: {path.name} — experiment(s) already exist: {', '.join(names)} (use --update to replace).",
            err=True,
        )
        return "skipped"

    if not confirm:
        action_word = "update" if any_exists else "create"
        prompt = f"Load {path.name} → {len(definitions)} experiment(s) ({action_word})?"
        if not click.confirm(prompt, default=True):
            click.echo(f"  Skipped {path.name}")
            return "skipped"

    result = load_yaml_content(db, str(path), path.read_text(encoding="utf-8"), update=update)
    if result in ("created", "updated"):
        db.commit()
    return result


def load_yaml_paths(paths: list[Path], *, update: bool, confirm: bool) -> int:
    from model_lounge_app.database.connection import get_db_session

    loaded = skipped = failed = 0
    with get_db_session() as db:
        for yaml_path in paths:
            result = load_yaml_file(db, yaml_path, update=update, confirm=confirm)
            if result in ("created", "updated"):
                loaded += 1
            elif result == "failed":
                failed += 1
            else:
                skipped += 1
    click.echo(f"Done: {loaded} loaded, {skipped} skipped.")
    return 1 if failed > 0 else 0
