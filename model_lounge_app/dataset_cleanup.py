"""Helpers for dataset registry cleanup."""

from __future__ import annotations

from pathlib import Path

from model_lounge_app.schemas.dataset import DatasetFileDeleteError


def try_delete_dataset_file(uri: str) -> str | None:
    """Delete a dataset file at ``uri``. Returns an error message, or None on success."""
    if not uri or not uri.strip():
        return "empty uri"

    path = Path(uri)
    if not path.is_file():
        return "not a regular file or does not exist"

    try:
        path.unlink()
    except OSError as exc:
        return str(exc)

    return None


def delete_dataset_file(
    dataset_id: str,
    uri: str,
) -> DatasetFileDeleteError | None:
    error = try_delete_dataset_file(uri)
    if error is None:
        return None
    return DatasetFileDeleteError(id=dataset_id, uri=uri, error=error)
