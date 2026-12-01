"""Deterministic synthetic project history for demos and tests."""

import hashlib
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from repo_radar.tree import indent_complexity

END = datetime(2025, 6, 30, tzinfo=timezone.utc)
SPAN_DAYS = 420
BOT = "dependabot[bot]"
HUMANS = ["Ada Example", "Ben Sample", "Cy Demo", "Dee Placeholder", "Eli Fixture", "Fay Mock", "Gus Stub", "Hal Dummy"]
CORE = ["engine", "parser", "scheduler", "cache", "planner", "executor", "registry", "lexer",
        "optimizer", "storage", "events", "codec", "index", "resolver", "compiler", "metrics"]  # fmt: skip
API = ["router", "auth", "users", "orders", "billing", "search", "webhooks", "uploads",
       "sessions", "limits", "exports", "health", "tokens", "audit", "mailer", "pagination"]  # fmt: skip
UI = ["render", "layout", "theme", "forms", "tables", "charts", "modal", "nav",
      "toast", "icons", "grid", "tabs", "tooltip", "wizard", "sidebar", "footer"]  # fmt: skip
HOT = ["src/core/engine.py", "src/core/scheduler.py", "src/api/router.py", "src/ui/render.py", "src/core/planner.py"]
LEGACY = ["src/legacy/old_sync.py", "src/legacy/old_report.py"]


@dataclass
class Step:
    """One synthetic commit: files mapped to new content lines (None = deleted)."""

    commit: str
    when: datetime
    author: str
    subject: str
    changes: dict[str, list[str] | None]


@dataclass
class Sample:
    """Synthetic history, file table and the commit steps behind them."""

    history: pd.DataFrame
    files: pd.DataFrame
    steps: list[Step]


def generate(commits: int = 600, authors: int = 8, seed: int = 42) -> Sample:
    """Build a deterministic fake project history.

    Args:
        commits: Total number of commits (at least 40).
        authors: Number of human authors (1 to 8); one bot is always added.
        seed: Seed for the numpy generator.
    """
    commits = max(commits, 40)
    humans = HUMANS[: max(1, min(authors, len(HUMANS)))]
    rng = np.random.default_rng(seed)
    src = [f"src/core/{n}.py" for n in CORE] + [f"src/api/{n}.py" for n in API] + [f"src/ui/{n}.py" for n in UI]
    paired = src[:10] + src[16:22] + src[32:36]
    pair = {s: f"tests/test_{s.split('/')[-1]}" for s in paired}
    docs = [f"docs/{n}.md" for n in ["intro", "setup", "design", "api", "faq", "ui", "ops", "notes"]]
    cfgs = ["config/settings.toml", "config/logging.toml", "config/ci.yaml", "config/deps.txt"]
    live = src + list(pair.values()) + docs + cfgs + ["README.md", "pyproject.toml"]
    order = HOT + [p for p in rng.permutation(src) if p not in HOT]
    weights = np.array([1 / (i + 1) ** 1.1 for i in range(len(order))])
    weights /= weights.sum()

    def lead_of(path: str) -> str:
        d = path.split("/")[1] if path.startswith("src/") else path.split("/")[0]
        if d == "core":
            return humans[0] if rng.random() < 0.85 else humans[int(rng.integers(len(humans)))]
        pools = {"api": humans[1:3], "ui": humans[3:5], "docs": humans[5:6], "tests": humans[1:5]}
        pool = pools.get(d) or humans
        return pool[int(rng.integers(len(pool)))]

    n_bot, n_bulk = 14, 3
    n_regular = commits - 3 - n_bulk - n_bot
    days = sorted(rng.integers(0, SPAN_DAYS - 2, size=n_regular + n_bot + n_bulk + 1).tolist(), reverse=True)
    days[-1] = 0
    kinds = ["regular"] * (len(days) - n_bot - n_bulk) + ["bot"] * n_bot + ["bulk"] * n_bulk
    kinds = [kinds[i] for i in rng.permutation(len(kinds))]
    events: list[tuple[datetime, str]] = [(END - timedelta(days=SPAN_DAYS - 1, hours=-9), "scaffold")]
    seen: set[datetime] = {events[0][0]}
    for day, kind in zip(days, kinds, strict=True):
        when = END - timedelta(days=int(day)) + timedelta(hours=8, seconds=int(rng.integers(0, 32000)))
        while when in seen:
            when += timedelta(seconds=1)
        seen.add(when)
        events.append((when, kind))
    events.append((END - timedelta(days=45, hours=-12), "delete"))
    events.sort()

    state: dict[str, list[str]] = {}
    counter = [0]
    base = {p: (5 if p in HOT else 2 if "/core/" in p else 1) for p in live + LEGACY}

    def new_lines(path: str, n: int) -> list[str]:
        out = []
        for _ in range(n):
            counter[0] += 1
            lvl = min(max(int(rng.normal(base[path], 1.0)), 0), 8)
            out.append(" " * (4 * lvl) + f"line_{counter[0]}")
        return out

    def touch(path: str, changes: dict[str, list[str] | None]) -> None:
        cur = state.get(path, [])
        small = path in HOT
        d = min(int(rng.integers(0, 6 if small else 15)), len(cur))
        a = int(rng.integers(1, 6 if small else 25))
        keep = sorted(rng.permutation(len(cur))[: len(cur) - d].tolist()) if cur else []
        state[path] = [cur[i] for i in keep] + new_lines(path, a)
        changes[path] = list(state[path])

    steps: list[Step] = []
    for i, (when, kind) in enumerate(events):
        changes: dict[str, list[str] | None] = {}
        subject = "Update"
        author = humans[0]
        if kind == "scaffold":
            for p in live + LEGACY:
                state[p] = new_lines(p, int(rng.integers(15, 30)) if p in HOT else int(rng.integers(20, 70)))
                changes[p] = list(state[p])
            subject = "Initial import"
        elif kind == "delete":
            for p in LEGACY:
                state.pop(p)
                changes[p] = None
            subject = "Remove legacy modules"
        elif kind == "bulk":
            for p in live:
                state[p] = state[p][:-1] + new_lines(p, 1)
                changes[p] = list(state[p])
            subject = "Reformat all files"
        elif kind == "bot":
            author = BOT
            touch(cfgs[int(rng.integers(len(cfgs)))], changes)
            subject = "Bump dependencies"
        else:
            main = str(rng.choice(order, p=weights))
            author = lead_of(main)
            picked = [main]
            if rng.random() < 0.35:
                picked.append(str(rng.choice(order, p=weights)))
            for s in list(picked):
                if s in pair and rng.random() < 0.65:
                    picked.append(pair[s])
            if rng.random() < 0.06:
                picked.append(docs[int(rng.integers(len(docs)))])
            for p in dict.fromkeys(picked):
                touch(p, changes)
            if rng.random() < 0.25:
                subject = "Fix: handle edge case"
            if rng.random() < 0.03:
                author = humans[int(rng.integers(len(humans)))]
        steps.append(Step(hashlib.sha1(f"{seed}-{i}".encode()).hexdigest(), when, author, subject, changes))
    return Sample(_history(steps), _files(state), steps)


def _history(steps: list[Step]) -> pd.DataFrame:
    prev: dict[str, list[str]] = {}
    rows = []
    for n, s in enumerate(steps):
        stamp = s.when.strftime("%Y-%m-%dT%H:%M:%SZ")
        fix = int("Fix" in s.subject)
        for path, new in sorted(s.changes.items()):
            old = prev.get(path, [])
            if new is None:
                added, deleted = 0, len(old)
                prev.pop(path, None)
            else:
                oldset, newset = set(old), set(new)
                added = len([x for x in new if x not in oldset])
                deleted = len([x for x in old if x not in newset])
                prev[path] = new
            rows.append((s.commit, s.author, stamp, 0 if n == 0 else 1, fix, path, added, deleted))
    cols = ["commit", "author", "timestamp", "parents", "is_fix", "path", "added", "deleted"]
    return pd.DataFrame(rows, columns=cols)


def _files(state: dict[str, list[str]]) -> pd.DataFrame:
    rows = []
    for path in sorted(state):
        c = indent_complexity("\n".join(state[path]) + "\n")
        rows.append((path, c.loc, c.indent_complexity))
    return pd.DataFrame(rows, columns=["path", "loc", "indent_complexity"])


def write_git_repo(sample: Sample, target: Path) -> None:
    """Create a real git repository holding the sample history (``git fast-import``)."""
    target.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", "init", "-q", "-b", "main", str(target)], check=True, env=env)
    out = bytearray()

    def data(blob: bytes) -> None:
        out.extend(b"data %d\n" % len(blob) + blob + b"\n")

    for i, s in enumerate(sample.steps, start=1):
        stamp = b"%d +0000" % int(s.when.timestamp())
        mail = s.author.split()[0].lower().replace("[bot]", "")
        who = s.author.encode() + b" <" + mail.encode() + b"@example.invalid>"
        out.extend(b"commit refs/heads/main\nmark :%d\nauthor " % i + who + b" " + stamp)
        out.extend(b"\ncommitter " + who + b" " + stamp + b"\n")
        data(s.subject.encode())
        if i > 1:
            out.extend(b"from :%d\n" % (i - 1))
        for path, lines in sorted(s.changes.items()):
            if lines is None:
                out.extend(b"D " + path.encode() + b"\n")
            else:
                out.extend(b"M 100644 inline " + path.encode() + b"\n")
                data(("\n".join(lines) + "\n").encode())
    subprocess.run(["git", "-C", str(target), "fast-import", "--quiet"], input=bytes(out), check=True, env=env)
    subprocess.run(["git", "-C", str(target), "reset", "-q", "--hard", "main"], check=True, env=env)
