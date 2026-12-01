"""Change coupling between files."""

import pandas as pd

PAIR_COLUMNS = [
    "file_a", "file_b", "shared_commits", "rev_a", "rev_b", "degree",
    "confidence_a_to_b", "confidence_b_to_a", "cross_module",
]  # fmt: skip


def coupling_degree(pair: int, rev_a: int, rev_b: int) -> float:
    """``pair / ((rev_a + rev_b) / 2)``."""
    return pair / ((rev_a + rev_b) / 2)


def module_of(path: str) -> str:
    """First path segment, or ``(root)`` for top-level files."""
    return path.split("/", 1)[0] if "/" in path else "(root)"


def coupling_pairs(rows: pd.DataFrame, min_pair_commits: int, min_degree: float) -> pd.DataFrame:
    """Compute coupled file pairs from ``commit``/``path`` rows (vectorized)."""
    if rows.empty:
        return pd.DataFrame(columns=PAIR_COLUMNS)
    rows = rows[["commit", "path"]].drop_duplicates()
    rev = rows.groupby("path").size()
    merged = rows.merge(rows, on="commit", suffixes=("_a", "_b"))
    merged = merged[merged["path_a"] < merged["path_b"]]
    pairs = merged.groupby(["path_a", "path_b"]).size().rename("shared_commits").reset_index()
    pairs = pairs[pairs["shared_commits"] >= min_pair_commits].copy()
    if pairs.empty:
        return pd.DataFrame(columns=PAIR_COLUMNS)
    pairs["rev_a"] = pairs["path_a"].map(rev).astype(int)
    pairs["rev_b"] = pairs["path_b"].map(rev).astype(int)
    pairs["degree"] = pairs["shared_commits"] / ((pairs["rev_a"] + pairs["rev_b"]) / 2)
    pairs["confidence_a_to_b"] = pairs["shared_commits"] / pairs["rev_a"]
    pairs["confidence_b_to_a"] = pairs["shared_commits"] / pairs["rev_b"]
    pairs = pairs[pairs["degree"] >= min_degree - 1e-9].copy()
    pairs["cross_module"] = pairs["path_a"].map(module_of) != pairs["path_b"].map(module_of)
    pairs = pairs.rename(columns={"path_a": "file_a", "path_b": "file_b"})
    pairs = pairs.sort_values(
        ["degree", "shared_commits", "file_a", "file_b"], ascending=[False, False, True, True], kind="stable"
    )
    return pairs[PAIR_COLUMNS].reset_index(drop=True)
