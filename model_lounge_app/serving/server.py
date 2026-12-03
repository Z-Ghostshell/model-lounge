from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from model_lounge_app.serving.fetcher import ArtifactFetchError, fetch_artifact_metadata, fetch_artifact_to_tempdir
from model_lounge_app.serving.loaders import get_loader
from model_lounge_app.serving.loaders.base import ModelLoader

logger = logging.getLogger(__name__)


class PredictBody(BaseModel):
    instances: list[dict[str, Any]] = Field(min_length=1)


def create_model_server_app(*, artifact_id: str, backend_url: str) -> FastAPI:
    state: dict[str, Any] = {"loader": None, "tempdir": None, "format": None}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        logger.info("Fetching artifact %s from %s", artifact_id, backend_url)
        try:
            metadata_payload = fetch_artifact_metadata(backend_url=backend_url, artifact_id=artifact_id)
            model_format = metadata_payload.get("format") or "unknown"
            metadata = metadata_payload.get("metadata") or {}
            tempdir, root = fetch_artifact_to_tempdir(backend_url=backend_url, artifact_id=artifact_id)
            loader: ModelLoader = get_loader(model_format)
            loader.load(str(root), metadata)
            state["loader"] = loader
            state["tempdir"] = tempdir
            state["format"] = model_format
            logger.info("Model server ready for artifact %s (format=%s)", artifact_id, model_format)
        except (ArtifactFetchError, ValueError) as exc:
            logger.exception("Failed to load artifact %s", artifact_id)
            state["load_error"] = str(exc)
        yield
        tempdir = state.get("tempdir")
        if tempdir is not None:
            tempdir.cleanup()

    app = FastAPI(title="Model Lounge Model Server", version="0.1.0", lifespan=lifespan)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> dict[str, str]:
        loader = state.get("loader")
        if loader is not None and loader.ready:
            return {"status": "ready"}
        error = state.get("load_error")
        if error:
            raise HTTPException(status_code=503, detail=error)
        raise HTTPException(status_code=503, detail="Model not loaded")

    @app.post("/predict")
    async def predict(body: PredictBody) -> dict[str, Any]:
        loader = state.get("loader")
        if loader is None or not loader.ready:
            raise HTTPException(status_code=503, detail="Model not ready")
        try:
            # Inference is CPU-bound and would otherwise block the event loop,
            # starving /healthz and /readyz under concurrent load (the liveness
            # probe then times out and kubelet restarts the pod mid-request).
            predictions = await run_in_threadpool(loader.predict, body.instances)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"predictions": predictions}

    return app
