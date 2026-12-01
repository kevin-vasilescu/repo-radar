"""Read-only git extraction of change history."""

import re
import subprocess
from collections.abc import Iterator
from datetime import timezone

import pandas as pd

from repo_radar.fixes import fix_commit
from repo_radar.globs import matches_any

UNIT_SEP = "\x1f"
LOG_FORMAT = "%x1e%H%x1f%aN%x1f%aI%x1f%P%x1f%s"


class GitError(Exception):
    """Raised for expected git failures with a friendly message."""


def git_args(repo: str, *args: str) -> list[str]:
    """Build a safe git argument list for ``repo``."""
    return ["git", "-C", repo, "-c", "core.quotepath=false", "-c", "log.showSignature=false", *args]


def _run(repo: str, *args: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(git_args(repo, *args), capture_output=True, check=False)
    except FileNotFoundError as exc:
        raise GitError("git is not installed. Install it from https://git-scm.com") from exc


def explain(stderr: bytes, repo: str) -> GitError:
    """Translate git stderr into a friendly error."""
    err = stderr.decode("utf-8", "replace").strip()
    low = err.lower()
    if "not a git repository" in low:
        return GitError(f"{repo} is not a git repository.")
    if "dubious ownership" in low:
        return GitError(
            f"git refuses to read {repo} (dubious ownership). Run: git config --global --add safe.directory {repo}"
        )
    if "does not have any commits" in low or "bad default revision" in low:
        return GitError("The repository is empty (no commits).")
    if "unknown revision" in low or "bad revision" in low or "ambiguous argument" in low:
        return GitError("Unknown ref.")
    return GitError(err or "git failed.")


def _reject_dash(name: str, value: str | None) -> None:
    if value is not None and value.startswith("-"):
        raise GitError(f"Invalid {name}: values starting with '-' are not allowed.")


def parse_log_stream(chunks: Iterator[bytes]) -> Iterator[tuple[str, str, str, int, str, str, str]]:
    """Parse ``git log --numstat -z`` output incrementally.

    Observed format: each commit starts with 0x1e, then
    ``hash 0x1f author 0x1f iso-date 0x1f parents 0x1f subject`` terminated by NUL,
    then (for commits with changes) a newline followed by NUL-terminated
    ``added TAB deleted TAB path`` entries.

    Yields:
        One ``(commit, author, iso_date, parents, subject, "added<TAB>deleted", path)``
        tuple per changed path.
    """
    buf = b""
    for chunk in chunks:
        buf += chunk
        *done, buf = buf.split(b"\x1e")
        for rec in done:
            if rec:
                yield from _record(rec)
    if buf:
        yield from _record(buf)


def _record(rec: bytes) -> Iterator[tuple[str, str, str, int, str, str, str]]:
    head, _, rest = rec.partition(b"\0")
    fields = head.decode("utf-8", "replace").split(UNIT_SEP)
    commit, author, when, parents = fields[0], fields[1], fields[2], fields[3]
    subject = UNIT_SEP.join(fields[4:])
    for entry in rest.lstrip(b"\n").split(b"\0"):
        if not entry:
            continue
        added, deleted, path = entry.decode("utf-8", "replace").split("\t", 2)
        yield commit, author, when, len(parents.split()), subject, f"{added}\t{deleted}", path


def read_history(
    repo: str,
    ref: str = "HEAD",
    since: str | None = None,
    exclude: tuple[str, ...] = (),
    exclude_authors: str | None = None,
) -> tuple[pd.DataFrame, list[str]]:
    """Extract per-file change rows from a git repository (read-only).

    Returns:
        The history table and a list of warnings.
    """
    _reject_dash("ref", ref)
    _reject_dash("--since", since)
    probe = _run(repo, "rev-parse", "--is-shallow-repository")
    if probe.returncode != 0:
        raise explain(probe.stderr, repo)
    warnings = ["Shallow clone: history is truncated."] if probe.stdout.strip() == b"true" else []
    cmd = git_args(repo, "log", "--no-renames", "--numstat", "-z", f"--format={LOG_FORMAT}")
    if since:
        cmd.append(f"--since={since}")
    cmd += [ref, "--"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout, stderr = proc.stdout, proc.stderr
    assert stdout is not None and stderr is not None
    rx = re.compile(exclude_authors) if exclude_authors else None
    rows = []
    stream = iter(lambda: stdout.read(1 << 16), b"")
    for commit, author, when, parents, subject, counts, path in parse_log_stream(stream):
        if (rx and rx.search(author)) or matches_any(path, exclude):
            continue
        added, deleted = counts.split("\t")
        ts = pd.Timestamp(when).tz_convert(timezone.utc)
        rows.append(
            (
                commit, author, ts.strftime("%Y-%m-%dT%H:%M:%SZ"), parents, int(fix_commit(subject)), path,
                None if added == "-" else int(added), None if deleted == "-" else int(deleted),
            )
        )  # fmt: skip
    err = stderr.read()
    if proc.wait() != 0:
        raise explain(err, repo)
    cols = ["commit", "author", "timestamp", "parents", "is_fix", "path", "added", "deleted"]
    frame = pd.DataFrame(rows, columns=cols).sort_values(["timestamp", "commit", "path"], kind="stable")
    return frame.reset_index(drop=True), warnings
