"""Markdown, JSON and CSV rendering of a :class:`RadarResult`."""

import json
import math
from typing import Any

import pandas as pd

from repo_radar.analysis import RadarResult

ND = 6


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if value is pd.NaT or value is pd.NA:
        return None
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else round(value, ND)
    return value


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    return [_clean(r) for r in frame.astype(object).to_dict("records")]


def headline(res: RadarResult) -> str:
    """Plain-English summary sentences."""
    k = res.kpis
    parts = []
    if res.bus:
        parts.append(f"Bus factor is {res.bus.value} of {res.bus.authors} authors.")
    parts.append(f"{k['risky_files']} files are single-owner hotspots.")
    top = res.hotspots(1)
    if len(top):
        row = top.iloc[0]
        parts.append(f"The hottest file is {row['path']} ({row['tier']}, {row['score']:.4f}).")
    if k["coupled_pairs"]:
        pct = res.config.min_coupling_degree * 100
        parts.append(f"{k['coupled_pairs']} file pairs change together more than {pct:.0f}% of the time.")
    else:
        parts.append("No file pairs are coupled at the configured thresholds.")
    return " ".join(parts)


def to_json(res: RadarResult) -> str:
    """Deterministic JSON document (sorted keys, 6-decimal rounding)."""
    cfg = res.config
    doc = {
        "as_of": res.as_of,
        "config": {
            "window_days": cfg.window_days, "half_life_days": cfg.half_life_days,
            "active_days": cfg.active_days, "bulk_commit_files": cfg.bulk_commit_files,
            "bulk_scope": cfg.bulk_scope, "min_pair_commits": cfg.min_pair_commits,
            "min_coupling_degree": cfg.min_coupling_degree, "ownership_threshold": cfg.ownership_threshold,
            "bus_factor_fraction": cfg.bus_factor_fraction, "tier_thresholds": list(cfg.tier_thresholds),
        },
        "headline": headline(res),
        "kpis": res.kpis,
        "bus_factor": None
        if res.bus is None
        else {
            "value": res.bus.value, "order": res.bus.order, "cumulative": res.bus.cumulative,
            "authors": res.bus.authors, "files": res.bus.files,
        },
        "hotspots": _records(res.hotspots().drop(columns=["in_population"])),
        "risky_files": [str(p) for p in res.risky_files()["path"]],
        "coupling": _records(res.coupling),
        "authors": _records(res.authors),
        "activity": _records(res.activity),
        "warnings": res.warnings,
    }  # fmt: skip
    return json.dumps(_clean(doc), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def to_csv(res: RadarResult) -> str:
    """Per-file table as CSV."""
    f = res.files.copy()
    f["owners"] = f["owners"].map(";".join)
    return f.round(ND).to_csv(index=False, lineterminator="\n")


def _fmt(v: Any) -> str:
    v = _clean(v)
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float):
        return f"{v:.{ND}f}".rstrip("0").rstrip(".")
    return str(v)


def table(frame: pd.DataFrame, columns: dict[str, str]) -> str:
    """Render selected columns as a Markdown table."""
    if frame.empty:
        return "_None._\n"
    lines = ["| " + " | ".join(columns.values()) + " |", "|" + "---|" * len(columns)]
    for rec in frame.astype(object).to_dict("records"):
        lines.append("| " + " | ".join(_fmt(rec[c]).replace("|", "\\|") for c in columns) + " |")
    return "\n".join(lines) + "\n"


def to_markdown(res: RadarResult, source: str = "") -> str:
    """Full Markdown report."""
    k, cfg = res.kpis, res.config
    start = pd.Timestamp(res.as_of) - pd.Timedelta(days=cfg.window_days - 1)
    out = ["# repo-radar report", ""]
    out.append(f"- As of: {res.as_of} (window {start:%Y-%m-%d} to {res.as_of}, {cfg.window_days} days)")
    if source:
        out.append(f"- Source: {source}")
    out.append(f"- Half-life: {cfg.half_life_days:g} days; bulk threshold: {cfg.bulk_commit_files} files ({cfg.bulk_scope})")
    out += ["", "## Headline", "", headline(res), ""]
    if res.warnings:
        out += ["## Warnings", ""] + [f"- {w}" for w in res.warnings] + [""]
    kp = [
        ("Commits in window", k["commits_in_window"]), ("Authors", k["authors_in_window"]),
        ("Active authors", k["active_authors"]), ("Files touched", k["files_touched"]),
        ("Added lines", k["added"]), ("Deleted lines", k["deleted"]), ("Churn", k["churn"]),
        ("Fix commits", k["fix_commits"]), ("Fix share", k["fix_share"]),
        ("Median files per commit", k["median_files_per_commit"]),
        ("Median churn per commit", k["median_churn_per_commit"]),
        ("Risky files", k["risky_files"]), ("Coupled pairs", k["coupled_pairs"]),
        ("Cross-module pairs", k["cross_module_pairs"]), ("Bus factor", k["bus_factor"]),
    ]  # fmt: skip
    out += ["## KPIs", "", "| KPI | Value |", "|---|---|"]
    out += [f"| {a} | {_fmt(b)} |" for a, b in kp]
    out += ["", "## Tiers", "", "| Tier | Files |", "|---|---|"]
    out += [f"| {t} | {n} |" for t, n in k["tiers"].items()]
    if not res.has_files:
        out += ["", "_No files.csv: tiers are indicative only (complexity assumed median)._"]
    cols = {
        "rank": "Rank", "path": "Path", "tier": "Tier", "score": "Score", "revisions": "Revisions",
        "churn": "Churn", "authors": "Authors", "fix_ratio": "Fix ratio", "main_owner": "Owner",
    }  # fmt: skip
    if res.has_files:
        cols["indent_complexity"] = "Complexity"
    out += ["", f"## Top {cfg.top} hotspots", "", table(res.hotspots(cfg.top), cols)]
    risky = {"path": "Path", "tier": "Tier", "score": "Score", "main_owner": "Owner"}
    out += ["## Knowledge-risk hotspots", "", table(res.risky_files(), risky)]
    cc = {
        "file_a": "File A", "file_b": "File B", "degree": "Degree", "confidence_a_to_b": "A to B",
        "confidence_b_to_a": "B to A", "shared_commits": "Shared", "cross_module": "Cross-module",
    }  # fmt: skip
    out += ["## Change coupling", "", table(res.coupling.head(cfg.top), cc)]
    out += ["## Bus factor", ""]
    if res.bus:
        out += [f"Bus factor {res.bus.value} (greedy heuristic) over {res.bus.files} files and {res.bus.authors} authors.", ""]
        out += ["| Step | Removed | Orphaned fraction |", "|---|---|---|"]
        steps = enumerate(zip(res.bus.order, res.bus.cumulative, strict=True), 1)
        out += [f"| {i} | {a} | {c:.4f} |" for i, (a, c) in steps]
    else:
        out.append("_No files considered._")
    acols = {
        "author": "Author", "commits": "Commits", "files_touched": "Files", "added": "Added", "deleted": "Deleted",
        "churn_share": "Churn share", "owned_files": "Owned", "main_owner_files": "Main owner of",
        "last_commit_date": "Last commit", "active": "Active",
    }  # fmt: skip
    out += ["", "## Authors", "", table(res.authors, acols)]
    mcols = {"month": "Month", "commits": "Commits", "active_authors": "Authors", "added": "Added",
             "deleted": "Deleted", "fix_share": "Fix share"}  # fmt: skip
    out += ["## Monthly activity", "", table(res.activity, mcols)]
    out += [
        "## Assumptions and limitations", "",
        "Churn and indentation complexity indicate risk; they do not prove defects. Renames are not followed. "
        "Authors are identified by name (as resolved by .mailmap). Ownership uses lines changed in the window, "
        "not blame. Bus factor is a greedy heuristic. Co-change shows correlation, not causation. These metrics "
        "describe code and knowledge distribution, not individual productivity.", "",
    ]  # fmt: skip
    return "\n".join(out)
