"""CLI entry point for garminpy: root group and command wiring."""

from __future__ import annotations

from pathlib import Path

import click

from garminpy import (
    cli_analyse, cli_auth, cli_coach, cli_data, cli_fetch, cli_health, cli_init, cli_models, cli_plan, cli_runs,
    cli_sync, cli_ui,
)
from garminpy.client import DEFAULT_TOKEN_DIR
from garminpy.store import DEFAULT_DATA_DIR


@click.group()
@click.option("--data-dir", type=click.Path(path_type=Path), default=DEFAULT_DATA_DIR, show_default=True,
              envvar="GARMINPY_DATA_DIR", help="Base directory for stored data.")
@click.option("--token-dir", type=click.Path(path_type=Path), default=DEFAULT_TOKEN_DIR, show_default=True,
              envvar="GARMINPY_TOKEN_DIR", help="Directory holding Garmin auth tokens.")
@click.pass_context
def cli(ctx: click.Context, data_dir: Path, token_dir: Path) -> None:
    """garminpy: fetch, store and analyse Garmin Connect data locally."""
    ctx.ensure_object(dict)
    ctx.obj["data_dir"] = data_dir
    ctx.obj["token_dir"] = token_dir


cli_auth.register(cli)
cli_fetch.register(cli)
cli_data.register(cli)


@cli.group()
def analyse() -> None:
    """Analyse locally stored activity data (every command supports --json)."""


cli_analyse.register(analyse)
cli_models.register(analyse)
cli_plan.register(cli)
cli_health.register(cli)

cli_runs.register(analyse)
cli_coach.register(cli)
cli_ui.register(cli)
cli_init.register(cli)
cli_sync.register(cli)


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
