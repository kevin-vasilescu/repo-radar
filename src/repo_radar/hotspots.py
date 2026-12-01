"""Recency weights, percentile scoring and risk tiers."""

import numpy as np
import numpy.typing as npt


def recency_weight(age_days: float, half_life_days: float) -> float:
    """Return ``0.5 ** (age_days / half_life_days)``."""
    return float(0.5 ** (age_days / half_life_days))


def mid_rank_percentiles(values: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Mid-rank percentile of each value: ``(W + 0.5 * E) / N``."""
    arr = np.asarray(values, dtype=float)
    if arr.size == 0:
        return np.empty(0)
    ordered = np.sort(arr)
    below = np.searchsorted(ordered, arr, side="left")
    upto = np.searchsorted(ordered, arr, side="right")
    return (below + 0.5 * (upto - below)) / arr.size


def hotspot_scores(weighted: npt.ArrayLike, complexity: npt.ArrayLike | None) -> npt.NDArray[np.float64]:
    """Score = p(weighted revisions) * p(complexity), or * 0.5 if unknown."""
    p_rev = mid_rank_percentiles(weighted)
    p_cx = 0.5 if complexity is None else mid_rank_percentiles(complexity)
    return np.round(p_rev * p_cx, 9)


def risk_tier(score: float, thresholds: tuple[float, float, float]) -> str:
    """Map a score to CRITICAL, HIGH, MEDIUM or LOW (tolerance 1e-9)."""
    t1, t2, t3 = thresholds
    if score >= t1 - 1e-9:
        return "CRITICAL"
    if score >= t2 - 1e-9:
        return "HIGH"
    if score >= t3 - 1e-9:
        return "MEDIUM"
    return "LOW"
