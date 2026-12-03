from __future__ import annotations

import io
import shutil
import tarfile
import tempfile
from pathlib import Path

import httpx


class ArtifactFetchError(Exception):
    pass


def fetch_artifact_tarball(*, backend_url: str, artifact_id: str, dest_dir: str | Path) -> Path:
    """Download artifact tarball from the backend and extract to dest_dir."""
    base = backend_url.rstrip("/")
    url = f"{base}/api/v1/artifacts/{artifact_id}/download"
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)

    try:
        with httpx.Client(timeout=120.0) as client:
            response = client.get(url)
            response.raise_for_status()
            data = response.content
    except httpx.HTTPError as exc:
        raise ArtifactFetchError(f"Failed to download artifact {artifact_id}: {exc}") from exc

    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        archive.extractall(path=dest)
    return dest


def fetch_artifact_metadata(*, backend_url: str, artifact_id: str) -> dict:
    base = backend_url.rstrip("/")
    url = f"{base}/api/v1/artifacts/{artifact_id}"
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.get(url)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        raise ArtifactFetchError(f"Failed to fetch artifact metadata {artifact_id}: {exc}") from exc
    return payload


def fetch_artifact_to_tempdir(*, backend_url: str, artifact_id: str) -> tuple[tempfile.TemporaryDirectory[str], Path]:
    """Fetch artifact to a temporary directory. Caller must keep the TemporaryDirectory alive."""
    tmp = tempfile.TemporaryDirectory(prefix="ml-artifact-")
    root = Path(tmp.name)
    fetch_artifact_tarball(backend_url=backend_url, artifact_id=artifact_id, dest_dir=root)
    return tmp, root


def pack_artifact_dir(source_dir: str | Path) -> bytes:
    """Create a gzip tar archive of source_dir contents."""
    source = Path(source_dir)
    if not source.is_dir():
        raise FileNotFoundError(f"Artifact path not found: {source}")

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                archive.add(path, arcname=path.relative_to(source).as_posix())
    return buffer.getvalue()


def remove_path(path: str | Path) -> None:
    target = Path(path)
    if target.is_dir():
        shutil.rmtree(target, ignore_errors=True)
    elif target.exists():
        target.unlink(missing_ok=True)
