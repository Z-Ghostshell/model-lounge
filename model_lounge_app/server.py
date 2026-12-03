import click
import uvicorn


@click.group()
def server() -> None:
    """API server commands."""


@server.command("start")
@click.option("--host", default="0.0.0.0")
@click.option("--port", default=8031, type=int)
@click.option("--reload", is_flag=True, default=False)
def start(host: str, port: int, reload: bool) -> None:
    """Start the Model Lounge API server."""
    uvicorn.run("model_lounge_app.app:create_app", factory=True, host=host, port=port, reload=reload)
