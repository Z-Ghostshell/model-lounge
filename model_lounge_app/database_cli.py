import click
from alembic.config import Config

from alembic import command


@click.group()
def database() -> None:
    """Database migration commands."""


@database.command("upgrade")
@click.option("--revision", default="head")
def upgrade(revision: str) -> None:
    """Run Alembic migrations."""
    cfg = Config("alembic.ini")
    command.upgrade(cfg, revision)
    click.echo(f"Upgraded to {revision}")


@database.command("migrate")
@click.option("-m", "--message", required=True)
def migrate(message: str) -> None:
    """Create a new Alembic revision."""
    cfg = Config("alembic.ini")
    command.revision(cfg, message=message, autogenerate=True)
    click.echo("Migration created")
