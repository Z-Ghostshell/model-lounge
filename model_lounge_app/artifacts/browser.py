"""List and read text artifacts for an experiment run (local storage)."""

from __future__ import annotations

import json
import mimetypes
from dataclasses import dataclass
from pathlib import Path

from model_lounge_app.schemas.artifact_browser import ArtifactContentResponse, ArtifactFileEntry, ArtifactListResponse
from model_lounge_app.settings import get_settings

TEXT_EXTENSIONS = {
    ".json",
    ".yaml",
    ".yml",
    ".txt",
    ".md",
    ".html",
    ".htm",
    ".jsonl",
    ".xml",
    ".csv",
    ".log",
}
MAX_PREVIEW_BYTES = 512_000


@dataclass(frozen=True)
class _Root:
    label: str
    path: Path


def _is_previewable(path: Path) -> bool:
    if path.suffix.lower() in TEXT_EXTENSIONS:
        return True
    return path.name in ("manifest.yaml", "entities.jsonl")


def _media_type(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "text/plain"


def _discover_roots(experiment_id: str, run_id: str) -> list[_Root]:
    settings = get_settings()
    roots: list[_Root] = []
    run_base = Path(settings.ARTIFACT_LOCAL_ROOT) / experiment_id / run_id

    if run_base.is_dir():
        for file_path in sorted(run_base.glob("*.json")):
            if file_path.is_file():
                roots.append(_Root(label=f"materialized/{file_path.name}", path=file_path.resolve()))
        for sub in sorted(run_base.iterdir()):
            if sub.is_dir():
                roots.append(_Root(label=sub.name, path=sub.resolve()))

    return roots


def _iter_files(roots: list[_Root]) -> list[ArtifactFileEntry]:
    entries: list[ArtifactFileEntry] = []
    seen: set[str] = set()

    for root in roots:
        if root.path.is_file():
            rel = root.label
            if rel not in seen:
                seen.add(rel)
                entries.append(
                    ArtifactFileEntry(
                        path=rel,
                        name=root.path.name,
                        size_bytes=root.path.stat().st_size,
                        previewable=_is_previewable(root.path),
                        root=root.label.split("/")[0],
                    )
                )
            continue

        for file_path in sorted(root.path.rglob("*")):
            if not file_path.is_file():
                continue
            inner = file_path.relative_to(root.path).as_posix()
            rel = f"{root.label}/{inner}" if inner else root.label
            if rel in seen:
                continue
            seen.add(rel)
            entries.append(
                ArtifactFileEntry(
                    path=rel,
                    name=file_path.name,
                    size_bytes=file_path.stat().st_size,
                    previewable=_is_previewable(file_path),
                    root=root.label.split("/")[0],
                )
            )
    return entries


def _resolve_path(roots: list[_Root], relative: str) -> Path:
    rel = relative.strip().lstrip("/")
    if ".." in rel.split("/"):
        raise ValueError("invalid path")

    for root in roots:
        prefix = root.label + "/"
        if rel == root.label and root.path.is_file():
            return root.path
        if rel.startswith(prefix):
            suffix = rel[len(prefix) :]
            candidate = (root.path / suffix).resolve()
            if candidate.is_relative_to(root.path.resolve()):
                return candidate
        if root.path.is_file() and rel == root.label:
            return root.path

    raise FileNotFoundError(relative)


def _read_artifact_content(file_path: Path, relative_path: str) -> ArtifactContentResponse:
    if not file_path.is_file():
        raise FileNotFoundError(relative_path)

    if not _is_previewable(file_path):
        raise ValueError("file is not previewable as text")

    size = file_path.stat().st_size
    truncated = size > MAX_PREVIEW_BYTES
    raw = file_path.read_bytes()[:MAX_PREVIEW_BYTES]

    content = raw.decode("utf-8", errors="replace")
    if file_path.suffix.lower() == ".json":
        try:
            content = json.dumps(json.loads(content), indent=2)
        except json.JSONDecodeError:
            pass

    return ArtifactContentResponse(
        path=relative_path,
        content=content,
        media_type=_media_type(file_path),
        truncated=truncated,
        size_bytes=size,
    )


def list_run_artifacts(
    *,
    experiment_id: str,
    run_id: str,
) -> ArtifactListResponse:
    roots = _discover_roots(experiment_id, run_id)
    return ArtifactListResponse(run_id=run_id, files=_iter_files(roots))


def read_run_artifact(
    *,
    experiment_id: str,
    run_id: str,
    relative_path: str,
) -> ArtifactContentResponse:
    roots = _discover_roots(experiment_id, run_id)
    file_path = _resolve_path(roots, relative_path)
    return _read_artifact_content(file_path, relative_path)


def _discover_step_roots(experiment_id: str, run_id: str, step_id: str) -> list[_Root]:
    """Discover artifact roots scoped to a single step."""
    settings = get_settings()
    roots: list[_Root] = []
    run_base = Path(settings.ARTIFACT_LOCAL_ROOT) / experiment_id / run_id

    materialized = run_base / f"{step_id}.json"
    if materialized.is_file():
        roots.append(_Root(label=f"materialized/{materialized.name}", path=materialized.resolve()))

    step_dir = run_base / step_id
    if step_dir.is_dir():
        roots.append(_Root(label=step_id, path=step_dir.resolve()))

    return roots


def list_step_artifacts(
    *,
    experiment_id: str,
    run_id: str,
    step_id: str,
) -> ArtifactListResponse:
    roots = _discover_step_roots(experiment_id, run_id, step_id)
    return ArtifactListResponse(run_id=run_id, files=_iter_files(roots))


def read_step_artifact(
    *,
    experiment_id: str,
    run_id: str,
    step_id: str,
    relative_path: str,
) -> ArtifactContentResponse:
    roots = _discover_step_roots(experiment_id, run_id, step_id)
    file_path = _resolve_path(roots, relative_path)
    return _read_artifact_content(file_path, relative_path)
