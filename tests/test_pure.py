import math

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from repo_radar import (
    anonymize_authors, bus_factor, coupling_pairs, fix_commit, indent_complexity,
    matches, mid_rank_percentiles, recency_weight,
)  # fmt: skip
from repo_radar.coupling import coupling_degree, module_of
from repo_radar.hotspots import hotspot_scores, risk_tier
from repo_radar.ownership import owner_set, ownership_shares


@pytest.mark.parametrize(
    "path,pattern,expected",
    [
        ("yarn.lock", "**/*.lock", True), ("a/b/yarn.lock", "**/*.lock", True),
        ("yarn.lock.bak", "**/*.lock", False), ("vendor/x.js", "vendor/**", True),
        ("vendor/a/b.js", "vendor/**", True), ("vendors/x.js", "vendor/**", False),
        ("src/vendor/x.js", "vendor/**", False), ("a.py", "*.py", True),
        ("src/a.py", "*.py", False), ("src/a/x.py", "src/*/x.py", True),
        ("src/a/b/x.py", "src/*/x.py", False), ("src/vendor/x.js", "**/vendor/**", True),
        ("a/c.py", "a/**/c.py", True), ("a/b/d/c.py", "a/**/c.py", True),
    ],
)  # fmt: skip
def test_globs(path: str, pattern: str, expected: bool) -> None:
    assert matches(path, pattern) is expected


@pytest.mark.parametrize(
    "subject,expected",
    [("Fix: handle null", True), ("fix(parser): crash", True), ("Fixes #12", True),
     ("bugfix for X", True), ("hotfix", True), ("regression test added", True),
     ("Prefix names", False), ("debug logging", False), ("Add feature", False)],
)  # fmt: skip
def test_fix(subject: str, expected: bool) -> None:
    assert fix_commit(subject) is expected


def test_indent_example_1() -> None:
    c = indent_complexity("def f(x):\n    if x:\n        return 1\n\n\treturn 2\n")
    assert (c.loc, c.indent_complexity, c.max_level) == (4, 4, 2)


@pytest.mark.parametrize("text,level", [("   x", 0), ("\t\tx", 2), ("  \tx", 1), ("    x\r\n", 1)])
def test_indent_levels(text: str, level: int) -> None:
    assert indent_complexity(text).indent_complexity == level


def test_indent_empty_and_blank() -> None:
    assert indent_complexity("").loc == 0
    assert indent_complexity("   \n\t\n").loc == 0


def test_recency() -> None:
    assert recency_weight(0, 90) == 1.0
    assert recency_weight(90, 90) == 0.5
    assert recency_weight(180, 90) == 0.25
    assert math.isclose(recency_weight(45, 90), 0.70710678, abs_tol=1e-8)
    assert sum(recency_weight(a, 90) for a in (0, 90, 180)) == 1.75


def test_percentiles_example_3() -> None:
    assert list(mid_rank_percentiles([10, 10, 4, 2, 1])) == pytest.approx([0.8, 0.8, 0.5, 0.3, 0.1])
    scores = hotspot_scores([10, 10, 4, 2, 1], [100, 300, 300, 50, 10])
    assert list(scores) == pytest.approx([0.40, 0.64, 0.40, 0.09, 0.01])
    tiers = [risk_tier(s, (0.81, 0.49, 0.25)) for s in scores]
    assert tiers == ["MEDIUM", "HIGH", "MEDIUM", "LOW", "LOW"]
    assert list(hotspot_scores([3, 3, 3], [1, 1, 1])) == [0.25] * 3
    assert list(hotspot_scores([5], None)) == [0.25]
    assert len(mid_rank_percentiles([])) == 0


def test_ownership_example_4() -> None:
    sh = ownership_shares({"alice": 60, "bob": 30, "carol": 10})
    assert owner_set(sh, 0.30) == {"alice", "bob"}
    assert owner_set(sh, 0.31) == {"alice"}
    assert owner_set(sh, 0.70) == {"alice"}
    assert owner_set(ownership_shares({"bob": 50, "alice": 50}), 0.3) == {"alice", "bob"}
    assert ownership_shares({}) == {}


def test_bus_factor_example_5() -> None:
    sets = {"f1": {"A"}, "f2": {"A"}, "f3": {"A"}, "f4": {"A", "B"}, "f5": {"B"},
            "f6": {"B"}, "f7": {"C"}, "f8": {"C", "B"}, "f9": {"C"}, "f10": {"D"}}  # fmt: skip
    churn = {"A": 4.0, "B": 3.0, "C": 2.0, "D": 1.0}
    for frac, value, order in [(0.3, 1, ["A"]), (0.5, 2, ["A", "B"]), (0.6, 2, ["A", "B"]), (0.7, 3, ["A", "B", "C"])]:
        res = bus_factor(sets, churn, frac)
        assert res is not None and res.value == value and res.order == order
    res = bus_factor(sets, churn, 0.7)
    assert res is not None and res.cumulative == pytest.approx([0.3, 0.6, 0.9])
    single = bus_factor({"x": {"A"}, "y": {"A"}}, {"A": 1.0}, 0.5)
    assert single is not None and single.value == 1
    assert bus_factor({}, {}, 0.5) is None


def test_coupling_example_6() -> None:
    commits = {"c1": "ab", "c2": "ab", "c3": "ab", "c4": "a", "c5": "ac", "c6": "b"}
    rows = pd.DataFrame([(c, p) for c, ps in commits.items() for p in ps], columns=["commit", "path"])
    res = coupling_pairs(rows, 3, 0.3)
    assert len(res) == 1
    r = res.iloc[0]
    assert (r["file_a"], r["file_b"], r["shared_commits"], r["rev_a"], r["rev_b"]) == ("a", "b", 3, 5, 4)
    assert r["degree"] == pytest.approx(0.666667, abs=1e-6)
    assert r["confidence_a_to_b"] == pytest.approx(0.6) and r["confidence_b_to_a"] == pytest.approx(0.75)
    assert len(coupling_pairs(rows, 1, 0.3)) == 2
    assert coupling_degree(1, 5, 1) == pytest.approx(1 / 3)
    assert coupling_pairs(rows.iloc[0:0], 1, 0.1).empty
    assert coupling_pairs(rows, 3, 0.67).empty


def test_cross_module() -> None:
    assert module_of("a/x.py") != module_of("b/y.py")
    assert module_of("a/x.py") == module_of("a/z.py")
    assert module_of("README.md") != module_of("a/x.py")
    assert module_of("README.md") == module_of("LICENSE")


def test_anonymize_example_9() -> None:
    h = pd.DataFrame({
        "author": ["alice", "bob", "carol"],
        "timestamp": pd.to_datetime(["2025-02-01T09:00Z", "2025-02-01T09:00Z", "2025-01-01T09:00Z"]),
    })  # fmt: skip
    assert list(anonymize_authors(h)["author"]) == ["dev-02", "dev-03", "dev-01"]
    many = pd.DataFrame({"author": [f"u{i:03d}" for i in range(120)],
                         "timestamp": pd.date_range("2025-01-01", periods=120, tz="UTC")})  # fmt: skip
    assert anonymize_authors(many)["author"].iloc[0] == "dev-001"


@given(st.lists(st.floats(0, 1e6, allow_nan=False), min_size=1, max_size=40))
def test_percentile_properties(values: list[float]) -> None:
    p = mid_rank_percentiles(values)
    assert ((p > 0) & (p <= 1)).all()
    perm = np.random.default_rng(0).permutation(len(values))
    assert np.allclose(mid_rank_percentiles(np.array(values)[perm]), p[perm])
    for i, vi in enumerate(values):
        for j, vj in enumerate(values):
            if vi > vj:
                assert p[i] >= p[j]


@given(st.floats(0, 1e3), st.floats(1, 1e3))
def test_recency_properties(age: float, half: float) -> None:
    w = recency_weight(age, half)
    assert 0 < w <= 1
    assert recency_weight(age + 1, half) <= w


@given(st.text(alphabet=" \tabc\n", max_size=200))
def test_indent_properties(text: str) -> None:
    c = indent_complexity(text)
    assert c.indent_complexity >= 0 and c.loc <= len(text.split("\n"))
    assert indent_complexity(text + "\n  \n\t\n") == c
