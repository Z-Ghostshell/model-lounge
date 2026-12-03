import click

from model_lounge_app.database_cli import database
from model_lounge_app.experiment_cli import experiment
from model_lounge_app.poller_cli import poller
from model_lounge_app.run_cli import run
from model_lounge_app.server import server
from model_lounge_app.serving_cli import model_server


@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx: click.Context) -> None:
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


cli.add_command(server)
cli.add_command(database)
cli.add_command(experiment)
cli.add_command(run)
cli.add_command(poller)
cli.add_command(model_server)


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
