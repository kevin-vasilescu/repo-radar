"""Builds the small git repository of worked Example 11."""

from pathlib import Path

from tests.conftest import git


def build(root: Path) -> Path:
    repo = root / "fixture"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "dir with space").mkdir()
    (repo / "dir with space" / "a b.py").write_text("x = 1\n")
    (repo / "bin.dat").write_bytes(b"\x00\x01\x02")
    (repo / "yarn.lock").write_text("lock\n")
    (repo / "crlf.py").write_bytes(b"def f():\r\n    return 1\r\n\r\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Fix: crash on empty input", when="2025-01-07T01:30:00+02:00")
    (repo / "\u00e9t\u00e9.py").write_text("y = 2\n")
    (repo / "dir with space" / "a b.py").write_text("x = 1\nx = 2\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Add feature", when="2025-01-08T10:00:00+00:00")
    git(repo, "commit", "-q", "--allow-empty", "-m", "Empty", when="2025-01-09T10:00:00+00:00")
    git(repo, "checkout", "-q", "-b", "side")
    (repo / "side.py").write_text("s = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Side work", when="2025-01-10T10:00:00+00:00")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge side", "side", when="2025-01-11T10:00:00+00:00")
    git(repo, "rm", "-q", "bin.dat")
    git(repo, "commit", "-q", "-m", "Remove binary", when="2025-01-12T10:00:00+00:00")
    (repo / "bot.py").write_text("b = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "Bump", when="2025-01-13T10:00:00+00:00", name="dependabot[bot]")
    return repo
