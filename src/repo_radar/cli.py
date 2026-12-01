"""Command line interface."""

import subprocess
from datetime import date
from pathlib import Path
from typing import Annotated

import pandas as pd
import typer

from repo_radar import __version__
from repo_radar.analysis import RadarResult, analyze
from repo_radar.anonymize import anonymize_authors
from repo_radar.config import Config, ConfigError
from repo_radar.gitlog import GitError, read_history
from repo_radar.io import (
    DataError, load_files, load_history, read_raw, validate_files_frame, validate_history_frame, write_extract,
)  # fmt: skip
from repo_radar.report.markdown import headline, table, to_csv, to_json, to_markdown
from repo_radar.sample_data import generate, write_git_repo
from repo_radar.tree import read_tree

app = typer.Typer(
    add_completion=False, no_args_is_help=True, help="Hotspots, bus factor, change coupling and ownership from git history."
)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"reporadar {__version__}")
        raise typer.Exit()


def _fail(message: str) -> typer.Exit:
    typer.secho(f"Error: {message}", fg=typer.colors.RED, err=True)
    return typer.Exit(1)


@app.callback()
def main(
    version: Annotated[bool, typer.Option("--version", callback=_version, is_eager=True, help="Show version.")] = False,
) -> None:
    """Hotspots, bus factor, change coupling and ownership from git history."""


def _config(**kw: object) -> Config:
    try:
        return Config(**kw)  # type: ignore[arg-type]
    except ConfigError as exc:
        raise _fail(str(exc)) from exc


def _extract(repo: Path, ref: str, since: str | None, cfg: Config, max_bytes: int) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    if not repo.is_dir():
        raise _fail(f"{repo} is not a directory.")
    try:
        hist, warns = read_history(str(repo), ref, since, cfg.excludes, cfg.author_regex)
        files = read_tree(str(repo), ref, cfg.excludes, max_bytes)
    except GitError as exc:
        raise _fail(str(exc)) from exc
    if hist.empty:
        raise _fail("No history rows found after exclusions.")
    return hist, files, warns


@app.command("analyze")
def analyze_cmd(
    source: Annotated[Path, typer.Argument(help="Git repository directory or history.csv")],
    files: Annotated[Path | None, typer.Option("--files", help="files.csv (CSV sources only)")] = None,
    ref: Annotated[str, typer.Option(help="Git ref (repositories only)")] = "HEAD",
    since: Annotated[str | None, typer.Option(help="Only commits since DATE (repositories only)")] = None,
    as_of: Annotated[str | None, typer.Option("--as-of", help="YYYY-MM-DD; default latest commit date")] = None,
    window_days: Annotated[int, typer.Option()] = 365,
    half_life_days: Annotated[float, typer.Option()] = 90,
    active_days: Annotated[int, typer.Option()] = 90,
    bulk_commit_files: Annotated[int, typer.Option()] = 50,
    bulk_scope: Annotated[str, typer.Option(help="coupling or all")] = "coupling",
    min_pair_commits: Annotated[int, typer.Option()] = 5,
    min_coupling_degree: Annotated[float, typer.Option()] = 0.30,
    ownership_threshold: Annotated[float, typer.Option()] = 0.30,
    bus_factor_fraction: Annotated[float, typer.Option()] = 0.50,
    exclude: Annotated[list[str] | None, typer.Option("--exclude", help="Path glob to exclude (repeatable)")] = None,
    no_default_excludes: Annotated[bool, typer.Option("--no-default-excludes")] = False,
    exclude_authors: Annotated[str | None, typer.Option("--exclude-authors", help="Regex of authors to drop")] = None,
    keep_bots: Annotated[bool, typer.Option("--keep-bots")] = False,
    anonymize: Annotated[bool, typer.Option("--anonymize")] = False,
    top: Annotated[int, typer.Option()] = 20,
    fmt: Annotated[str, typer.Option("--format", help="md, json or csv")] = "md",
    out: Annotated[Path | None, typer.Option("--out", help="Write the full report here")] = None,
    max_file_bytes: Annotated[int, typer.Option("--max-file-bytes")] = 1_000_000,
) -> None:
    """Analyze a repository or extracted CSVs and print a summary."""
    if fmt not in ("md", "json", "csv"):
        typer.secho("Error: --format must be md, json or csv.", fg=typer.colors.RED, err=True)
        raise typer.Exit(2)
    try:
        parsed = date.fromisoformat(as_of) if as_of else None
    except ValueError as exc:
        raise typer.BadParameter("--as-of must be YYYY-MM-DD") from exc
    kw: dict[str, object] = {
        "as_of": parsed, "window_days": window_days, "half_life_days": half_life_days, "active_days": active_days,
        "bulk_commit_files": bulk_commit_files, "bulk_scope": bulk_scope, "min_pair_commits": min_pair_commits,
        "min_coupling_degree": min_coupling_degree, "ownership_threshold": ownership_threshold,
        "bus_factor_fraction": bus_factor_fraction, "exclude": tuple(exclude or ()),
        "no_default_excludes": no_default_excludes, "keep_bots": keep_bots, "anonymize": anonymize, "top": top,
    }  # fmt: skip
    if exclude_authors is not None:
        kw["exclude_authors"] = exclude_authors
    cfg = _config(**kw)
    pre: list[str] = []
    tree: pd.DataFrame | None
    try:
        if source.is_dir():
            if files is not None:
                raise _fail("--files applies only to CSV sources.")
            hist, tree, pre = _extract(source, ref, since, cfg, max_file_bytes)
        elif source.is_file():
            hist = load_history(source)
            tree = load_files(files) if files else None
        else:
            raise _fail(f"{source} does not exist.")
        res = analyze(hist, tree, cfg)
    except DataError as exc:
        for problem in exc.problems:
            typer.secho(f"Error: {problem}", fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from exc
    except ValueError as exc:
        raise _fail(str(exc)) from exc
    res.warnings = pre + res.warnings
    _summary(res)
    if out is not None:
        text = {"md": to_markdown(res, str(source)), "json": to_json(res), "csv": to_csv(res)}[fmt]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        typer.echo(f"Report written to {out}")


def _summary(res: RadarResult) -> None:
    typer.echo(headline(res) + "\n")
    cols = {"rank": "Rank", "path": "Path", "tier": "Tier", "score": "Score", "revisions": "Revs", "main_owner": "Owner"}
    typer.echo("Top hotspots\n" + table(res.hotspots(10), cols))
    if res.kpis["risky_files"]:
        risky = {"path": "Path", "tier": "Tier", "main_owner": "Owner"}
        typer.echo("Knowledge-risk hotspots\n" + table(res.risky_files().head(10), risky))
    pairs = {"file_a": "A", "file_b": "B", "degree": "Degree", "shared_commits": "Shared"}
    typer.echo("Change coupling\n" + table(res.coupling.head(5), pairs))
    acols = {"author": "Author", "commits": "Commits", "churn_share": "Churn share", "owned_files": "Owned", "active": "Active"}
    typer.echo("Authors\n" + table(res.authors.head(10), acols))
    mcols = {"month": "Month", "commits": "Commits", "active_authors": "Authors", "added": "Added", "deleted": "Deleted"}
    typer.echo("Recent activity\n" + table(res.activity.tail(6), mcols))
    for warn in res.warnings:
        typer.secho(f"Warning: {warn}", fg=typer.colors.YELLOW)


@app.command("extract")
def extract_cmd(
    repo: Annotated[Path, typer.Argument(help="Git repository directory")],
    out: Annotated[Path, typer.Option("--out", help="Output directory")],
    ref: Annotated[str, typer.Option()] = "HEAD",
    since: Annotated[str | None, typer.Option()] = None,
    exclude: Annotated[list[str] | None, typer.Option("--exclude")] = None,
    no_default_excludes: Annotated[bool, typer.Option("--no-default-excludes")] = False,
    exclude_authors: Annotated[str | None, typer.Option("--exclude-authors")] = None,
    keep_bots: Annotated[bool, typer.Option("--keep-bots")] = False,
    max_file_bytes: Annotated[int, typer.Option("--max-file-bytes")] = 1_000_000,
    anonymize: Annotated[bool, typer.Option("--anonymize")] = False,
) -> None:
    """Write history.csv and files.csv from a git repository (read-only)."""
    kw: dict[str, object] = {
        "exclude": tuple(exclude or ()), "no_default_excludes": no_default_excludes, "keep_bots": keep_bots,
    }
    if exclude_authors is not None:
        kw["exclude_authors"] = exclude_authors
    cfg = _config(**kw)
    hist, tree, warns = _extract(repo, ref, since, cfg, max_file_bytes)
    if anonymize:
        hist = anonymize_authors(hist.assign(timestamp=pd.to_datetime(hist["timestamp"], utc=True)))
    write_extract(hist, tree, out)
    typer.echo(
        f"commits: {hist['commit'].nunique()}  change rows: {len(hist)}  "
        f"authors: {hist['author'].nunique()}  files: {len(tree)}"
    )
    typer.echo(f"Wrote {out / 'history.csv'} and {out / 'files.csv'}")
    for warn in warns:
        typer.secho(f"Warning: {warn}", fg=typer.colors.YELLOW)


@app.command("validate")
def validate_cmd(
    history: Annotated[Path, typer.Argument(help="history.csv")],
    files: Annotated[Path | None, typer.Option("--files")] = None,
) -> None:
    """Validate CSV inputs and print row-numbered problems."""
    problems: list[str] = []
    try:
        problems += [f"{history}: {p}" for p in validate_history_frame(read_raw(history))]
        if files:
            problems += [f"{files}: {p}" for p in validate_files_frame(read_raw(files))]
    except DataError as exc:
        problems += exc.problems
    if problems:
        for p in problems:
            typer.secho(f"Error: {p}", fg=typer.colors.RED, err=True)
        raise typer.Exit(1)
    typer.echo("OK: input files are valid.")


@app.command("sample")
def sample_cmd(
    out: Annotated[Path, typer.Option("--out", help="Output directory")],
    commits: Annotated[int, typer.Option()] = 600,
    authors: Annotated[int, typer.Option()] = 8,
    seed: Annotated[int, typer.Option()] = 42,
    repo: Annotated[bool, typer.Option("--repo", help="Also create a real git repository in OUT/repo")] = False,
) -> None:
    """Generate a deterministic synthetic project history."""
    data = generate(commits, authors, seed)
    write_extract(data.history, data.files, out)
    typer.echo(f"Wrote {out / 'history.csv'} ({len(data.history)} rows) and {out / 'files.csv'} ({len(data.files)} files)")
    if repo:
        try:
            write_git_repo(data, out / "repo")
        except (OSError, subprocess.CalledProcessError) as exc:
            raise _fail(f"could not create the git repository: {exc}") from exc
        typer.echo(f"Created git repository at {out / 'repo'}")
