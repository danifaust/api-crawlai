from __future__ import annotations

from pathlib import Path

import typer

from .catalog import build_catalog
from .crawl import crawl_site
from .pk_fetch import fetch_by_primary_key
from .profile_create import create_profile
from .report import build_report

app = typer.Typer(add_completion=False, no_args_is_help=True)
profile_app = typer.Typer(add_completion=False, no_args_is_help=True)
app.add_typer(profile_app, name="profile")


@profile_app.command("create")
def profile_create(
    homepage: str = typer.Option(..., "--homepage"),
    out: Path = typer.Option(..., "--out"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Run guided profile creation in a headful browser."""
    create_profile(homepage, out, verbose)


@app.command("crawl")
def crawl(
    profile: Path = typer.Option(..., "--profile"),
    user: str = typer.Option(..., "--user"),
    password: str = typer.Option(..., "--password"),
    out: Path = typer.Option(..., "--out"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Replay login and crawl using an existing profile."""
    crawl_site(profile, user, password, out, verbose)


@app.command("catalog")
def catalog(
    out: Path = typer.Option(..., "--out"),
) -> None:
    """Generate endpoint and model catalogs from raw capture."""
    build_catalog(out, include_by_pk=False)


@app.command("report")
def report(
    out: Path = typer.Option(..., "--out"),
) -> None:
    """Generate a summary report from crawl artifacts."""
    build_report(out)


@app.command("fetch-by-pk")
def fetch_by_pk(
    profile: Path = typer.Option(..., "--profile"),
    user: str = typer.Option(..., "--user"),
    password: str = typer.Option(..., "--password"),
    out: Path = typer.Option(..., "--out"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Refetch endpoints by primary key candidates."""
    fetch_by_primary_key(profile, user, password, out, verbose)
