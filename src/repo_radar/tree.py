"""Indentation complexity and repository tree reading."""

import subprocess
import threading
from dataclasses import dataclass

import pandas as pd

from repo_radar.gitlog import GitError, git_args
from repo_radar.globs import matches_any


@dataclass(frozen=True)
class Complexity:
    """Result of :func:`indent_complexity`."""

    loc: int
    indent_complexity: int
    max_level: int


def indent_complexity(text: str) -> Complexity:
    """Compute non-blank line count and indentation complexity of ``text``.

    A leading space counts 1 and a tab counts 4; level is width // 4.

    Args:
        text: File contents.

    Returns:
        Lines of code, the sum of indentation levels and the maximum level.
    """
    loc = total = peak = 0
    for raw in text.split("\n"):
        line = raw[:-1] if raw.endswith("\r") else raw
        if not line.strip():
            continue
        width = 0
        for ch in line:
            if ch == " ":
                width += 1
            elif ch == "\t":
                width += 4
            else:
                break
        level = width // 4
        loc += 1
        total += level
        peak = max(peak, level)
    return Complexity(loc, total, peak)


def read_tree(repo: str, ref: str, exclude: tuple[str, ...], max_file_bytes: int = 1_000_000) -> pd.DataFrame:
    """Read ``loc`` and ``indent_complexity`` for every text file at ``ref``.

    Uses one ``git ls-tree`` and one ``git cat-file --batch`` process.
    """
    listing = subprocess.run(git_args(repo, "ls-tree", "-r", "-z", "--long", ref), capture_output=True, check=False)
    if listing.returncode != 0:
        raise GitError(listing.stderr.decode("utf-8", "replace").strip())
    wanted: list[tuple[str, str]] = []
    for entry in listing.stdout.split(b"\0"):
        if not entry:
            continue
        meta, _, raw_path = entry.partition(b"\t")
        mode, kind, sha, size = meta.decode().split()
        path = raw_path.decode("utf-8", "replace")
        if kind != "blob" or mode in ("160000", "120000"):
            continue
        if int(size) > max_file_bytes or matches_any(path, exclude):
            continue
        wanted.append((path, sha))
    rows: list[tuple[str, int, int]] = []
    if wanted:
        proc = subprocess.Popen(
            git_args(repo, "cat-file", "--batch"),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        stdin, stdout = proc.stdin, proc.stdout
        assert stdin is not None and stdout is not None

        def feed() -> None:
            for _, sha in wanted:
                stdin.write(sha.encode() + b"\n")
            stdin.close()

        thread = threading.Thread(target=feed)
        thread.start()
        for path, _ in wanted:
            header = stdout.readline().split()
            body = stdout.read(int(header[2]))
            stdout.read(1)
            if b"\0" in body[:8000]:
                continue
            c = indent_complexity(body.decode("utf-8", "replace"))
            rows.append((path, c.loc, c.indent_complexity))
        thread.join()
        proc.wait()
    frame = pd.DataFrame(rows, columns=["path", "loc", "indent_complexity"])
    return frame.sort_values("path", kind="stable").reset_index(drop=True)
