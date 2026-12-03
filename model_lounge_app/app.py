"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from model_lounge_app.settings import Settings, get_settings

logger = logging.getLogger(__name__)


async def _restore_local_deployments_on_startup(settings: Settings) -> None:
    import httpx

    from model_lounge_app.database.connection import get_db_session
    from model_lounge_app.serving.deployments import restore_local_deployments

    health_url = f"{settings.model_server_backend_url().rstrip('/')}/health"
    for _ in range(50):
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(health_url, timeout=0.5)
                if response.status_code == 200:
                    break
        except httpx.HTTPError:
            pass
        await asyncio.sleep(0.1)
    else:
        logger.warning("API health check did not succeed before local deployment restore")
        return

    def _restore() -> int:
        with get_db_session() as db:
            return restore_local_deployments(db, settings)

    restored = await asyncio.to_thread(_restore)
    if restored:
        logger.info("Restored %d local deployment(s) on startup", restored)


def create_app() -> FastAPI:
    settings = get_settings()

    from model_lounge_app.engine.registry import get_registry

    get_registry().ensure_loaded()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if settings.AUTO_LOAD_EXPERIMENTS:
            from pathlib import Path

            from model_lounge_app.config_sync import sync_experiments_from_dir

            loaded = await asyncio.to_thread(
                sync_experiments_from_dir,
                Path(settings.EXPERIMENTS_CONFIG_DIR),
            )
            if loaded:
                logger.info("Startup auto-load: %d experiment YAML file(s) synced", loaded)

        restore_task = asyncio.create_task(_restore_local_deployments_on_startup(settings))

        yield

        restore_task.cancel()
        try:
            await restore_task
        except asyncio.CancelledError:
            pass

        from model_lounge_app.serving.drivers.local import reset_local_processes

        reset_local_processes()

    app = FastAPI(title="Model Lounge API", version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from model_lounge_app.routers import artifacts as artifacts_router
    from model_lounge_app.routers import datasets as datasets_router
    from model_lounge_app.routers import deployments as deployments_router
    from model_lounge_app.routers import experiments as experiments_router
    from model_lounge_app.routers import features as features_router
    from model_lounge_app.routers import load_envs as load_envs_router
    from model_lounge_app.routers import runs as runs_router
    from model_lounge_app.routers import steps as steps_router
    from model_lounge_app.routers import training_envs as training_envs_router

    app.include_router(experiments_router.router)
    app.include_router(runs_router.router)
    app.include_router(artifacts_router.router)
    app.include_router(deployments_router.router)
    app.include_router(datasets_router.router)
    app.include_router(training_envs_router.router)
    app.include_router(load_envs_router.router)
    app.include_router(steps_router.router)
    app.include_router(features_router.router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "healthy", "service": "model-lounge"}

    return app
