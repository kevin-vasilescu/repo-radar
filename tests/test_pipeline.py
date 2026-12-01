import json
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from typer.testing import CliRunner

from repo_radar import Config, analyze, load_files, load_history
from repo_radar.cli import app
from repo_radar.config import ConfigError
from repo_radar.gitlog import GitError, read_history
from repo_radar.io import DataError
from repo_radar.report import to_csv, to_json, to_markdown
from repo_radar.sample_data import generate
from repo_radar.tree import read_tree
from tests.conftest import FIX, needs_git
from tests.gitrepo import build

SMALL = FIX / "small"
runner = CliRunner()


def small(**kw: Any) -> Any:
    return analyze(load_history(SMALL / "history.csv"), load_files(SMALL / "files.csv"), Config(**kw))


def test_example_10_files() -> None:
    f = small().files.set_index("path")
    a, b, c = f.loc["a.py"], f.loc["b.py"], f.loc["c.py"]
    assert (a.revisions, a.added, a.deleted, a.churn, a.authors, a.fix_commits) == (3, 34, 6, 40, 2, 1)
    assert a.weighted_revisions == pytest.approx(1.75)
    assert a.fix_ratio == pytest.approx(1 / 3)
    assert str(a.first_change.date()) == "2024-06-30" and a.owners == ["alice"]
    assert (b.revisions, b.churn, b.weighted_revisions) == (2, 15, pytest.approx(1.25))
    assert c.weighted_revisions == pytest.approx(0.3125) and c.owners == ["alice", "bob"]
    assert c.main_owner == "bob" and c.fix_ratio == 0.5
    assert (a.score, b.score, c.score) == pytest.approx((5 / 12, 1 / 12, 5 / 36), abs=1e-9)
    assert (a.tier, b.tier, c.tier) == ("MEDIUM", "LOW", "LOW")
    assert list(small().hotspots()["path"]) == ["a.py", "c.py", "b.py"]
    assert small().risky_files().empty


def test_example_10_without_files() -> None:
    r = analyze(load_history(SMALL / "history.csv"))
    s = r.files.set_index("path")["score"]
    assert (s["a.py"], s["b.py"], s["c.py"]) == pytest.approx((5 / 12, 0.25, 1 / 12))
    assert any("indicative" in w for w in r.warnings)


def test_example_10_authors_kpis_activity() -> None:
    r = small()
    authors = r.authors.set_index("author")
    al, bo = authors.loc["alice"], authors.loc["bob"]
    assert (al.commits, al.files_touched, al.added, al.deleted, al.churn) == (2, 3, 75, 2, 77)
    assert al.churn_share == pytest.approx(77 / 135) and al.owned_files == 3 and al.main_owner_files == 2
    assert al.active and not bo.active
    assert (bo.owned_files, bo.main_owner_files, bo.churn) == (1, 1, 58)
    k = r.kpis
    assert (k["commits_in_window"], k["active_authors"], k["added"], k["deleted"], k["churn"]) == (4, 1, 119, 16, 135)
    assert (k["fix_commits"], k["fix_share"], k["median_files_per_commit"], k["median_churn_per_commit"]) == (2, 0.5, 1.5, 33.5)
    assert r.bus is not None and r.bus.value == 1 and r.bus.order == ["alice"] and r.bus.authors == 2
    act = r.activity.set_index("month")
    assert len(act) == 12 and act.index[0] == "2024-07" and act.index[-1] == "2025-06"
    assert (act.loc["2024-07", "added"], act.loc["2025-04", "deleted"]) == (40, 4)
    assert pd.isna(act.loc["2024-08", "fix_share"]) and act["commits"].sum() == 4


def test_example_10_coupling() -> None:
    assert small().coupling.empty
    c = small(min_pair_commits=2).coupling.iloc[0]
    assert (c.file_a, c.file_b, c.shared_commits, c.rev_a, c.rev_b) == ("a.py", "b.py", 2, 3, 2)
    assert c.degree == pytest.approx(0.8) and c.confidence_a_to_b == pytest.approx(2 / 3)
    assert c.confidence_b_to_a == 1.0 and not c.cross_module


def test_window_boundaries() -> None:
    assert small(window_days=7).kpis["commits_in_window"] == 1
    assert small(window_days=180).kpis["commits_in_window"] == 2
    assert small(window_days=181).kpis["commits_in_window"] == 3
    assert small(as_of=date(2025, 4, 1)).kpis["commits_in_window"] == 4
    assert small(active_days=91).kpis["active_authors"] == 2


def test_filters_and_drops() -> None:
    h = load_history(SMALL / "history.csv")
    extra = pd.DataFrame(
        [
            ("m1", "alice", "2025-06-01T00:00:00Z", 2, 0, "a.py", 1, 1),
            ("d1", "dependabot[bot]", "2025-06-02T00:00:00Z", 1, 0, "a.py", 1, 1),
            ("l1", "alice", "2025-06-03T00:00:00Z", 1, 0, "yarn.lock", 1, 1),
        ],
        columns=h.columns,
    )
    extra["timestamp"] = pd.to_datetime(extra["timestamp"], utc=True)
    files = load_files(SMALL / "files.csv")
    r = analyze(pd.concat([h, extra, h.iloc[[0]]]), files)
    k = r.kpis
    assert (k["merge_commits_dropped"], k["excluded_authors"], k["excluded_path_rows"], k["duplicate_rows_dropped"]) == (1, 1, 1, 1)
    assert r.files.set_index("path").loc["a.py", "revisions"] == 3
    keep = analyze(pd.concat([h, extra]), files, Config(keep_bots=True))
    assert keep.files.set_index("path").loc["a.py", "revisions"] == 4


def test_bulk_commits() -> None:
    rows = [("b1", "x", "2025-06-01T00:00:00Z", 1, 0, f"f{j}.py", 1, 0) for j in range(51)]
    rows += [("n1", "x", "2025-06-02T00:00:00Z", 1, 0, "f0.py", 1, 0)]
    h = pd.DataFrame(rows, columns=["commit", "author", "timestamp", "parents", "is_fix", "path", "added", "deleted"])
    assert analyze(h, config=Config(bulk_commit_files=50)).kpis["bulk_commits"] == 1
    assert analyze(h, config=Config(bulk_commit_files=51)).kpis["bulk_commits"] == 0
    assert set(analyze(h, config=Config(bulk_scope="all")).files["path"]) == {"f0.py"}
    default = analyze(h)
    assert default.files.set_index("path").loc["f0.py", "revisions"] == 2 and len(default.files) == 51
    assert default.coupling.empty


def test_row_order_independence_and_anonymize() -> None:
    h = load_history(SMALL / "history.csv")
    assert to_json(analyze(h.sample(frac=1, random_state=3))) == to_json(analyze(h))
    anon = analyze(h, config=Config(anonymize=True))
    assert set(anon.authors["author"]) == {"dev-01", "dev-02"}
    assert anon.kpis["churn"] == 135 and "alice" not in to_json(anon)


def test_reports_deterministic_and_clean() -> None:
    r = small(min_pair_commits=2)
    js = to_json(r)
    assert js == to_json(small(min_pair_commits=2)) and "NaN" not in js and "Infinity" not in js
    doc = json.loads(js)
    assert doc["hotspots"][0]["path"] == "a.py" and doc["kpis"]["bus_factor"] == 1
    md = to_markdown(r, "x")
    assert "a.py" in md and "Bus factor" in md and "@" not in md
    assert to_csv(r).startswith("path,")


def test_empty_after_filtering() -> None:
    h = load_history(SMALL / "history.csv")
    with pytest.raises(ValueError):
        analyze(h, config=Config(exclude=("**",)))
    with pytest.raises(ValueError):
        analyze(h.iloc[0:0])


@pytest.mark.parametrize(
    "kw",
    [{"window_days": 3}, {"half_life_days": 0}, {"bulk_scope": "x"}, {"min_coupling_degree": 0},
     {"tier_thresholds": (0.2, 0.5, 0.1)}, {"exclude_authors": "("}, {"top": 0}, {"risky_min_tier": "LOW"}],
)  # fmt: skip
def test_config_errors(kw: dict[str, Any]) -> None:
    with pytest.raises(ConfigError):
        Config(**kw)


def test_io_bom_crlf_and_errors(tmp_path: Path) -> None:
    text = (SMALL / "history.csv").read_text().replace("\n", "\r\n")
    p = tmp_path / "h.csv"
    p.write_bytes(b"\xef\xbb\xbf" + text.encode())
    assert len(load_history(p)) == 8
    bad = tmp_path / "bad.csv"
    bad.write_text(
        "commit,author,timestamp,parents,is_fix,path,added,deleted\n"
        "c,a,notadate,x,2,p,-1,\n,,2025-01-01T00:00:00Z,1,1,,1,1\n"
    )
    with pytest.raises(DataError) as e:
        load_history(bad)
    msgs = " ".join(e.value.problems)
    for needle in ("line 2: timestamp", "line 2: parents", "line 2: is_fix", "line 2: added", "line 3: author is empty"):
        assert needle in msgs
    for content in ("", "commit,author\n", "path,loc\na,1\n"):
        (tmp_path / "x.csv").write_text(content)
        with pytest.raises(DataError):
            load_history(tmp_path / "x.csv")
    (tmp_path / "f.csv").write_text("path,loc,indent_complexity\na,1,1\na,2,-3\n")
    with pytest.raises(DataError) as e2:
        load_files(tmp_path / "f.csv")
    assert any("duplicate" in m for m in e2.value.problems) and any("indent_complexity" in m for m in e2.value.problems)
    with pytest.raises(DataError):
        load_history(tmp_path / "missing.csv")


def test_sample_properties() -> None:
    a, b = generate(), generate()
    assert a.history.equals(b.history) and a.files.equals(b.files)
    k = analyze(a.history, a.files).kpis
    assert k["tiers"]["HIGH"] + k["tiers"]["CRITICAL"] >= 3
    assert k["coupled_pairs"] >= 2 and k["cross_module_pairs"] >= 1 and k["risky_files"] >= 1
    assert 1 <= k["bus_factor"] <= 3 and k["bulk_commits"] >= 1 and k["excluded_authors"] == 1
    assert k["deleted_or_renamed_files"] == 2 and a.history["commit"].nunique() == 600


@needs_git
def test_git_extraction_rows(tmp_path: Path) -> None:
    repo = build(tmp_path)
    hist, warns = read_history(str(repo), exclude_authors=r"\[bot\]$", exclude=("**/*.lock",))
    assert warns == []
    rows = {(r.path, r.author, r.timestamp, r.parents, r.is_fix, r.added, r.deleted) for r in hist.itertuples()}
    assert ("dir with space/a b.py", "Tester", "2025-01-06T23:30:00Z", 0, 1, 1, 0) in rows
    binary = hist[(hist["path"] == "bin.dat") & (hist["timestamp"] == "2025-01-06T23:30:00Z")]
    assert len(binary) == 1 and pd.isna(binary.iloc[0]["added"]) and pd.isna(binary.iloc[0]["deleted"])
    assert any(r[0] == "\u00e9t\u00e9.py" for r in rows)
    assert not any(r[0] in ("yarn.lock", "bot.py") for r in rows)
    assert hist["commit"].nunique() == 4 and not (hist["parents"] >= 2).any()
    removed = hist[(hist["path"] == "bin.dat") & (hist["timestamp"] == "2025-01-12T10:00:00Z")]
    assert len(removed) == 1
    t = read_tree(str(repo), "HEAD", ("**/*.lock",)).set_index("path")
    assert "bin.dat" not in t.index and "yarn.lock" not in t.index
    assert (t.loc["crlf.py", "loc"], t.loc["crlf.py", "indent_complexity"]) == (2, 1)
    assert t.loc["dir with space/a b.py", "loc"] == 2


@needs_git
def test_git_errors(tmp_path: Path) -> None:
    repo = build(tmp_path)
    with pytest.raises(GitError):
        read_history(str(repo), ref="--output=x")
    with pytest.raises(GitError, match="Unknown ref"):
        read_history(str(repo), ref="nope")
    with pytest.raises(GitError, match="not a git repository"):
        read_history(str(tmp_path))


@needs_git
def test_cli_end_to_end(tmp_path: Path) -> None:
    repo = build(tmp_path)
    ex = tmp_path / "ex"
    assert runner.invoke(app, ["extract", str(repo), "--out", str(ex), "--keep-bots"]).exit_code == 0
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    common = ["--format", "json", "--window-days", "400", "--keep-bots", "--as-of", "2025-02-01"]
    r1 = runner.invoke(app, ["analyze", str(ex / "history.csv"), "--files", str(ex / "files.csv"), "--out", str(a), *common])
    r2 = runner.invoke(app, ["analyze", str(repo), "--out", str(b), *common])
    assert r1.exit_code == 0 and r2.exit_code == 0, (r1.output, r2.output)
    assert a.read_text() == b.read_text()
    assert "@" not in (ex / "history.csv").read_text() and "Fix" not in (ex / "history.csv").read_text()
    anon = runner.invoke(app, ["extract", str(repo), "--out", str(tmp_path / "an"), "--anonymize"])
    assert anon.exit_code == 0 and "dev-01" in (tmp_path / "an" / "history.csv").read_text()


def test_cli_codes(tmp_path: Path) -> None:
    h, f = str(SMALL / "history.csv"), str(SMALL / "files.csv")
    ok = runner.invoke(app, ["analyze", h, "--files", f])
    assert ok.exit_code == 0 and "a.py" in ok.output and "0.4167" in ok.output
    assert "Bus factor is 1 of 2 authors" in ok.output
    pair = runner.invoke(app, ["analyze", h, "--files", f, "--min-pair-commits", "2"])
    assert "0.8" in pair.output and "b.py" in pair.output
    assert runner.invoke(app, ["analyze", str(tmp_path / "nope")]).exit_code == 1
    assert runner.invoke(app, ["analyze", str(tmp_path)]).exit_code == 1
    assert runner.invoke(app, ["analyze", h, "--window-days", "2"]).exit_code == 1
    assert runner.invoke(app, ["analyze", h, "--format", "xlsx"]).exit_code == 2
    assert runner.invoke(app, ["analyze", h, "--bogus"]).exit_code == 2
    assert runner.invoke(app, ["analyze", h, "--as-of", "yesterday"]).exit_code == 2
    assert runner.invoke(app, ["validate", h, "--files", f]).exit_code == 0
    assert runner.invoke(app, ["validate", str(tmp_path / "x.csv")]).exit_code == 1
    assert "0.1.0" in runner.invoke(app, ["--version"]).output
    out = tmp_path / "s"
    assert runner.invoke(app, ["sample", "--out", str(out), "--commits", "60"]).exit_code == 0
    csv_out = tmp_path / "o.csv"
    args = ["analyze", str(out / "history.csv"), "--files", str(out / "files.csv"), "--format", "csv", "--out", str(csv_out)]
    assert runner.invoke(app, args).exit_code == 0


@needs_git
def test_sample_repo_roundtrip(tmp_path: Path) -> None:
    out = tmp_path / "s"
    assert runner.invoke(app, ["sample", "--repo", "--commits", "80", "--out", str(out)]).exit_code == 0
    hist, _ = read_history(str(out / "repo"))
    expected = pd.read_csv(out / "history.csv")
    keys = ["timestamp", "path"]
    got = hist.drop(columns="commit").sort_values(keys).reset_index(drop=True)
    want = expected.drop(columns="commit").sort_values(keys).reset_index(drop=True)
    pd.testing.assert_frame_equal(got.astype(str), want.astype(str))


def test_git_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", "")
    with pytest.raises(GitError, match="not installed"):
        read_history(str(tmp_path))
