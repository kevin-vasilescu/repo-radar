"""Path glob matching with explicit, platform-independent semantics."""

import re
from functools import lru_cache


@lru_cache(maxsize=1024)
def _compile(pattern: str) -> re.Pattern[str]:
    segments = pattern.split("/")
    out: list[str] = []
    last = len(segments) - 1
    for i, seg in enumerate(segments):
        if seg == "**":
            out.append(".*" if i == last else "(?:.*/)?")
            continue
        part = "".join("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c) for c in seg)
        out.append(part if i == last else part + "/")
    return re.compile("".join(out))


def matches(path: str, pattern: str) -> bool:
    """Return True when a POSIX ``path`` matches ``pattern``.

    ``*`` and ``?`` never cross a slash. A whole segment ``**`` matches zero or
    more directories. Matching is case-sensitive.

    Args:
        path: Path relative to the repository root, using ``/`` separators.
        pattern: Glob pattern.

    Returns:
        Whether the whole path matches.
    """
    return _compile(pattern).fullmatch(path) is not None


def matches_any(path: str, patterns: tuple[str, ...]) -> bool:
    """Return True when ``path`` matches at least one pattern."""
    return any(matches(path, p) for p in patterns)
