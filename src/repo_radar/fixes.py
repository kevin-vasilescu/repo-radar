"""Bug-fix commit heuristic."""

import re

_FIX = re.compile(r"\b(fix|fixes|fixed|fixing|bug|bugs|bugfix|hotfix|defect|regression)\b", re.IGNORECASE)


def fix_commit(subject: str) -> bool:
    """Return True when a commit subject looks like a bug fix (heuristic)."""
    return _FIX.search(subject) is not None
