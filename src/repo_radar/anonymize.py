"""Deterministic author anonymization."""

import pandas as pd


def anonymize_authors(history: pd.DataFrame) -> pd.DataFrame:
    """Replace author names with ``dev-NN`` labels.

    Labels are assigned by earliest commit timestamp, then by name, so the
    mapping does not depend on row order.
    """
    first = history.groupby("author")["timestamp"].min().reset_index()
    first = first.sort_values(["timestamp", "author"], kind="stable")
    width = max(2, len(str(len(first))))
    mapping = {a: f"dev-{i:0{width}d}" for i, a in enumerate(first["author"], start=1)}
    out = history.copy()
    out["author"] = out["author"].map(mapping)
    return out
