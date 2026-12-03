"""Materializer: write/read step artifacts to local FS or GCS."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from model_lounge_app.settings import get_settings

logger = logging.getLogger(__name__)


class Materializer:
    def write(self, experiment_id: str, run_id: str, step_id: str, data: dict[str, Any]) -> str:
        settings = get_settings()

        if settings.ARTIFACT_STORAGE == "gcs" and settings.ARTIFACT_GCS_BUCKET:
            return self._write_gcs(settings.ARTIFACT_GCS_BUCKET, experiment_id, run_id, step_id, data)

        return self._write_local(settings.ARTIFACT_LOCAL_ROOT, experiment_id, run_id, step_id, data)

    def read(self, artifact_path: str) -> dict[str, Any]:
        if artifact_path.startswith("gs://"):
            return self._read_gcs(artifact_path)
        return self._read_local(artifact_path)

    def _write_local(self, root: str, experiment_id: str, run_id: str, step_id: str, data: dict[str, Any]) -> str:
        dir_path = Path(root) / experiment_id / run_id
        dir_path.mkdir(parents=True, exist_ok=True)
        file_path = dir_path / f"{step_id}.json"
        with open(file_path, "w") as f:
            json.dump(data, f, default=str)
        logger.debug("Materialized %s -> %s", step_id, file_path)
        return str(file_path)

    def _read_local(self, path: str) -> dict[str, Any]:
        with open(path) as f:
            return json.load(f)

    def _write_gcs(self, bucket: str, experiment_id: str, run_id: str, step_id: str, data: dict[str, Any]) -> str:
        try:
            from google.cloud import storage as gcs_storage
        except ImportError:
            logger.warning("google-cloud-storage not installed, falling back to local")
            settings = get_settings()
            return self._write_local(settings.ARTIFACT_LOCAL_ROOT, experiment_id, run_id, step_id, data)

        client = gcs_storage.Client()
        blob_path = f"artifacts/{experiment_id}/{run_id}/{step_id}.json"
        blob = client.bucket(bucket).blob(blob_path)
        blob.upload_from_string(json.dumps(data, default=str), content_type="application/json")
        gcs_uri = f"gs://{bucket}/{blob_path}"
        logger.debug("Materialized %s -> %s", step_id, gcs_uri)
        return gcs_uri

    def _read_gcs(self, gcs_uri: str) -> dict[str, Any]:
        from google.cloud import storage as gcs_storage

        parts = gcs_uri.replace("gs://", "").split("/", 1)
        bucket_name, blob_path = parts[0], parts[1]
        client = gcs_storage.Client()
        blob = client.bucket(bucket_name).blob(blob_path)
        return json.loads(blob.download_as_text())
