"""Ownership shares, owner sets and greedy bus factor."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BusFactor:
    """Result of :func:`bus_factor`."""

    value: int
    order: list[str]
    cumulative: list[float]
    authors: int
    files: int


def ownership_shares(churn: dict[str, float]) -> dict[str, float]:
    """Normalize per-author values into shares summing to 1."""
    total = sum(churn.values())
    return {a: v / total for a, v in churn.items()} if total > 0 else {}


def owner_set(shares: dict[str, float], threshold: float) -> set[str]:
    """Authors with share >= threshold; falls back to the top author."""
    owners = {a for a, s in shares.items() if s >= threshold - 1e-9}
    if owners or not shares:
        return owners
    return {sorted(shares, key=lambda a: (-shares[a], a))[0]}


def bus_factor(owner_sets: dict[str, set[str]], author_churn: dict[str, float], fraction: float) -> BusFactor | None:
    """Greedy bus factor: smallest k whose removal orphans >= ``fraction`` of files.

    A heuristic: at each step remove the author orphaning the most additional
    files (ties: higher churn, then name).
    """
    total = len(owner_sets)
    if total == 0:
        return None
    removed: set[str] = set()
    order: list[str] = []
    cumulative: list[float] = []
    candidates = set(author_churn) | {a for s in owner_sets.values() for a in s}
    while candidates - removed:

        def gain(author: str) -> int:
            trial = removed | {author}
            return sum(1 for s in owner_sets.values() if s and s <= trial)

        best = min(candidates - removed, key=lambda a: (-gain(a), -author_churn.get(a, 0.0), a))
        removed.add(best)
        order.append(best)
        orphaned = sum(1 for s in owner_sets.values() if s and s <= removed)
        cumulative.append(orphaned / total)
        if orphaned / total >= fraction - 1e-9:
            break
    return BusFactor(len(order), order, cumulative, len(candidates), total)
