"""Model server CLI."""

import click
import uvicorn

from model_lounge_app.serving.server import create_model_server_app
from model_lounge_app.settings import get_settings


@click.group()
def model_server() -> None:
    """Run an inference model server for a registered artifact."""


@model_server.command("start")
@click.option("--artifact-id", required=True, help="Registered model artifact UUID")
@click.option("--host", default="0.0.0.0", show_default=True)
@click.option("--port", default=None, type=int, help="Listen port (default: SERVING_CONTAINER_PORT)")
@click.option("--backend-url", default=None, help="Model Lounge backend base URL for artifact fetch")
def start(artifact_id: str, host: str, port: int | None, backend_url: str | None) -> None:
    """Start the model server HTTP process."""
    settings = get_settings()
    listen_port = port or settings.SERVING_CONTAINER_PORT
    backend = (backend_url or settings.model_server_backend_url()).rstrip("/")
    app = create_model_server_app(artifact_id=artifact_id, backend_url=backend)
    uvicorn.run(app, host=host, port=listen_port, log_level="info")
