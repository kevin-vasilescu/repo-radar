"""End-to-end analysis pipeline (see docs/architecture.md)."""

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from repo_radar.anonymize import anonymize_authors
from repo_radar.config import TIERS, Config
from repo_radar.coupling import coupling_pairs
from repo_radar.globs import matches_any
from repo_radar.hotspots import hotspot_scores, risk_tier
from repo_radar.ownership import BusFactor, bus_factor


@dataclass
class RadarResult:
    """All tables and indicators produced by :func:`analyze`."""

    config: Config
    as_of: date
    files: pd.DataFrame
    coupling: pd.DataFrame
    ownership: pd.DataFrame
    authors: pd.DataFrame
    activity: pd.DataFrame
    kpis: dict[str, Any]
    bus: BusFactor | None
    has_files: bool
    warnings: list[str] = field(default_factory=list)

    def hotspots(self, top: int | None = None) -> pd.DataFrame:
        """Ranked files in the scored population."""
        out = self.files[self.files["in_population"]].sort_values("rank")
        return out if top is None else out.head(top)

    def risky_files(self) -> pd.DataFrame:
        """Hotspots at or above the risky tier with a single owner."""
        return self.files[self.files["risky"]].sort_values("rank")


def _share_table(rows: pd.DataFrame, threshold: float) -> pd.DataFrame:
    ac = rows.groupby(["path", "author"]).agg(churn=("churn", "sum"), revs=("commit", "size")).reset_index()
    ac["file_churn"] = ac.groupby("path")["churn"].transform("sum")
    ac["file_revs"] = ac.groupby("path")["revs"].transform("sum")
    safe = ac["file_churn"].where(ac["file_churn"] > 0, 1)
    ac["share"] = np.where(ac["file_churn"] > 0, ac["churn"] / safe, ac["revs"] / ac["file_revs"])
    ac = ac.sort_values(["path", "share", "author"], ascending=[True, False, True], kind="stable")
    ac["main"] = ~ac.duplicated("path")
    hit = ac["share"] >= threshold - 1e-9
    any_hit = hit.groupby(ac["path"]).transform("any")
    ac["owner"] = hit | (ac["main"] & ~any_hit)
    return ac.reset_index(drop=True)


def _median(s: pd.Series) -> float | None:
    return None if s.empty else float(s.median())


def _to_date(ts: pd.Series) -> pd.Series:
    return ts.dt.tz_convert("UTC").dt.tz_localize(None).dt.normalize()


def analyze(history: pd.DataFrame, files: pd.DataFrame | None = None, config: Config | None = None) -> RadarResult:
    """Run the full analysis on a history table and optional files table."""
    cfg = config or Config()
    warnings: list[str] = []
    k: dict[str, Any] = {}
    h = history.copy()
    if h.empty:
        raise ValueError("History is empty.")
    h["timestamp"] = pd.to_datetime(h["timestamp"], utc=True)
    h = h.sort_values(["commit", "path", "timestamp"], kind="stable").reset_index(drop=True)
    h["date"] = _to_date(h["timestamp"])
    as_of = cfg.as_of or h["date"].max().date()
    as_ts = pd.Timestamp(as_of)
    h["churn"] = h["added"].fillna(0).astype(int) + h["deleted"].fillna(0).astype(int)

    n = len(h)
    h = h[h["date"] <= as_ts]
    k["rows_after_as_of"] = n - len(h)
    rx = cfg.author_regex
    bots: set[str] = set()
    if rx:
        pat = re.compile(rx)
        bots = {a for a in h["author"].unique() if pat.search(a)}
    k["excluded_author_rows"] = int(h["author"].isin(bots).sum())
    k["excluded_authors"] = len(bots)
    h = h[~h["author"].isin(bots)]
    bad = {p for p in h["path"].unique() if matches_any(p, cfg.excludes)}
    k["excluded_path_rows"] = int(h["path"].isin(bad).sum())
    h = h[~h["path"].isin(bad)]
    merges = h["parents"] >= 2
    k["merge_commits_dropped"] = int(h.loc[merges, "commit"].nunique())
    h = h[~merges]
    before = len(h)
    h = h.drop_duplicates(["commit", "path"], keep="first")
    k["duplicate_rows_dropped"] = before - len(h)
    meta = ["author", "timestamp", "parents", "is_fix"]
    first = h.groupby("commit")[meta].transform("first")
    diff = (h[meta] != first).any(axis=1)
    k["inconsistent_commits"] = int(h.loc[diff, "commit"].nunique())
    if k["inconsistent_commits"]:
        h = h.copy()
        h[meta] = first
        h["date"] = _to_date(h["timestamp"])
        warnings.append(f"{k['inconsistent_commits']} commits had inconsistent metadata; first row used.")
    if h.empty:
        raise ValueError("No history rows remain after filtering.")

    span = h.groupby("path")["date"].agg(first_change="min", last_change="max")
    start = as_ts - pd.Timedelta(days=cfg.window_days)
    win = h[h["date"] > start].copy()
    k["rows_outside_window"] = len(h) - len(win)
    if win.empty:
        raise ValueError("No history rows fall inside the analysis window.")
    win["age_days"] = (as_ts - win["date"]).dt.days
    win["weight"] = 0.5 ** (win["age_days"] / cfg.half_life_days)
    win["added0"] = win["added"].fillna(0).astype(int)
    win["deleted0"] = win["deleted"].fillna(0).astype(int)

    commits = win.groupby("commit").agg(
        author=("author", "first"), date=("date", "first"), is_fix=("is_fix", "first"),
        files=("path", "nunique"), churn=("churn", "sum"), added=("added0", "sum"), deleted=("deleted0", "sum"),
    )  # fmt: skip
    commits["bulk"] = commits["files"] > cfg.bulk_commit_files
    bulk_ids = set(commits.index[commits["bulk"]])
    k["bulk_commits"] = len(bulk_ids)
    if bulk_ids:
        warnings.append(f"{len(bulk_ids)} bulk commits (> {cfg.bulk_commit_files} files) detected.")

    has_files = files is not None
    rows = win if cfg.bulk_scope == "coupling" else win[~win["commit"].isin(bulk_ids)]
    if files is not None:
        known = set(files["path"])
        k["deleted_or_renamed_files"] = len(set(rows["path"]) - known)
        rows = rows[rows["path"].isin(known)]
    else:
        warnings.append("files.csv not provided: hotspot tiers are indicative only.")
        k["deleted_or_renamed_files"] = 0

    stats = rows.groupby("path").agg(
        revisions=("commit", "size"), added=("added0", "sum"), deleted=("deleted0", "sum"),
        weighted_revisions=("weight", "sum"), authors=("author", "nunique"), fix_commits=("is_fix", "sum"),
    )  # fmt: skip
    stats["churn"] = stats["added"] + stats["deleted"]
    stats["fix_ratio"] = stats["fix_commits"] / stats["revisions"]
    stats = stats.join(span)
    stats["age_days"] = (as_ts - stats["last_change"]).dt.days
    if files is not None:
        stats = files.set_index("path").join(stats, how="left")
        k["files_without_revisions"] = int(stats["revisions"].isna().sum())
        for c in ("revisions", "added", "deleted", "churn", "authors", "fix_commits"):
            stats[c] = stats[c].fillna(0).astype(int)
        stats["weighted_revisions"] = stats["weighted_revisions"].fillna(0.0)
    else:
        k["files_without_revisions"] = 0
    stats["in_population"] = stats["revisions"] >= 1
    pop = stats[stats["in_population"]]
    stats["score"] = 0.0
    if len(pop):
        cx = pop["indent_complexity"] if files is not None else None
        stats.loc[pop.index, "score"] = hotspot_scores(pop["weighted_revisions"], cx)
    stats["tier"] = [risk_tier(s, cfg.tier_thresholds) for s in stats["score"]]
    stats = stats.reset_index().rename(columns={"index": "path"})
    stats = stats.sort_values(
        ["in_population", "score", "weighted_revisions", "path"], ascending=[False, False, False, True], kind="stable"
    ).reset_index(drop=True)
    stats["rank"] = np.where(stats["in_population"], np.arange(1, len(stats) + 1), 0)

    own = _share_table(rows, cfg.ownership_threshold)
    owners = own[own["owner"]].groupby("path")["author"].apply(list)
    mains = own[own["main"]].set_index("path")["author"]
    stats["owners"] = stats["path"].map(lambda p: sorted(owners.get(p, [])))
    stats["main_owner"] = stats["path"].map(mains)
    stats["single_owner"] = stats["owners"].map(len) == 1
    tier_ix = {t: i for i, t in enumerate(TIERS)}
    stats["risky"] = (
        stats["in_population"] & stats["single_owner"] & (stats["tier"].map(tier_ix) <= tier_ix[cfg.risky_min_tier])
    )
    owner_sets = {p: set(o) for p, o in zip(stats["path"], stats["owners"], strict=True) if o}
    author_churn = rows.groupby("author")["churn"].sum().astype(float).to_dict()
    bus = bus_factor(owner_sets, author_churn, cfg.bus_factor_fraction)

    coup = coupling_pairs(rows[~rows["commit"].isin(bulk_ids)], cfg.min_pair_commits, cfg.min_coupling_degree)

    ag = commits.groupby("author").agg(
        commits=("churn", "size"), added=("added", "sum"), deleted=("deleted", "sum"), last_commit_date=("date", "max")
    )
    ag["files_touched"] = win.groupby("author")["path"].nunique()
    ag["churn"] = ag["added"] + ag["deleted"]
    total_churn = ag["churn"].sum()
    ag["churn_share"] = ag["churn"] / total_churn if total_churn > 0 else np.nan
    ag["owned_files"] = own[own["owner"]].groupby("author").size()
    ag["main_owner_files"] = own[own["main"]].groupby("author").size()
    ag[["owned_files", "main_owner_files"]] = ag[["owned_files", "main_owner_files"]].fillna(0).astype(int)
    ag["active"] = ag["last_commit_date"] > as_ts - pd.Timedelta(days=cfg.active_days)
    ag = ag.reset_index().sort_values(["churn", "author"], ascending=[False, True], kind="stable").reset_index(drop=True)

    months = pd.period_range((start + pd.Timedelta(days=1)).to_period("M"), as_ts.to_period("M"), freq="M")
    cm = commits.assign(month=commits["date"].dt.to_period("M"))
    act = cm.groupby("month").agg(
        commits=("churn", "size"), active_authors=("author", "nunique"),
        added=("added", "sum"), deleted=("deleted", "sum"), fixes=("is_fix", "sum"),
    ).reindex(months, fill_value=0)  # fmt: skip
    act["fix_share"] = act["fixes"] / act["commits"].where(act["commits"] > 0)
    act = act.drop(columns="fixes")
    act.index = act.index.astype(str)
    act = act.reset_index().rename(columns={"index": "month"})

    nc = len(commits)
    fixes = int(commits["is_fix"].sum())
    k.update(
        commits_in_window=nc, authors_in_window=int(commits["author"].nunique()), active_authors=int(ag["active"].sum()),
        files_touched=int(win["path"].nunique()), added=int(commits["added"].sum()), deleted=int(commits["deleted"].sum()),
        churn=int(commits["churn"].sum()), fix_commits=fixes, fix_share=fixes / nc if nc else None,
        median_files_per_commit=_median(commits["files"]), median_churn_per_commit=_median(commits["churn"]),
        tiers={t: int(((stats["tier"] == t) & stats["in_population"]).sum()) for t in TIERS},
        risky_files=int(stats["risky"].sum()), coupled_pairs=len(coup),
        cross_module_pairs=int(coup["cross_module"].sum()) if len(coup) else 0,
        bus_factor=bus.value if bus else None, files_considered=len(owner_sets),
    )  # fmt: skip
    if (as_ts - h["date"].min()).days < cfg.window_days:
        warnings.append("History is shorter than the analysis window.")
    if nc < 30:
        warnings.append(f"Only {nc} commits in the window; results may be noisy.")
    for key, label in (
        ("rows_after_as_of", "rows after as_of ignored"),
        ("rows_outside_window", "rows outside the window"),
        ("merge_commits_dropped", "merge commits ignored"),
        ("duplicate_rows_dropped", "duplicate (commit, path) rows dropped"),
        ("excluded_author_rows", "rows of excluded authors"),
        ("excluded_path_rows", "rows of excluded paths"),
        ("deleted_or_renamed_files", "window paths missing from files.csv (deleted or renamed)"),
        ("files_without_revisions", "files in files.csv without window revisions"),
    ):
        if k[key]:
            warnings.append(f"{k[key]} {label}.")

    result = RadarResult(cfg, as_of, stats, coup, own, ag, act, k, bus, has_files, warnings)
    return _anonymize_result(result, h) if cfg.anonymize else result


def _anonymize_result(res: RadarResult, history: pd.DataFrame) -> RadarResult:
    labelled = anonymize_authors(history)
    mapping = dict(zip(history["author"], labelled["author"], strict=True))

    def swap(a: object) -> object:
        return mapping.get(a, a) if isinstance(a, str) else a

    res.files["owners"] = res.files["owners"].map(lambda o: sorted(mapping.get(a, a) for a in o))
    res.files["main_owner"] = res.files["main_owner"].map(swap)
    res.authors["author"] = res.authors["author"].map(swap)
    res.ownership["author"] = res.ownership["author"].map(swap)
    if res.bus:
        res.bus = BusFactor(
            res.bus.value, [mapping.get(a, a) for a in res.bus.order], res.bus.cumulative, res.bus.authors, res.bus.files
        )
    return res
