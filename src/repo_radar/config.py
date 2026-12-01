"""Analysis configuration."""

import re
from dataclasses import dataclass
from datetime import date

DEFAULT_EXCLUDES: tuple[str, ...] = (
    "**/package-lock.json", "**/yarn.lock", "**/pnpm-lock.yaml", "**/poetry.lock",
    "**/Cargo.lock", "**/Gemfile.lock", "**/go.sum", "**/*.lock", "**/*.min.js",
    "**/*.min.css", "**/*.map", "**/*.snap", "**/node_modules/**", "**/vendor/**",
    "dist/**", "build/**", "**/__pycache__/**", "**/*.pyc", "**/*.svg", "**/*.png",
    "**/*.jpg", "**/*.jpeg", "**/*.gif", "**/*.ico", "**/*.pdf",
)  # fmt: skip
DEFAULT_BOT_REGEX = r"(?i)(\[bot\]$|^dependabot|^renovate|^github-actions|^snyk)"
TIERS = ("CRITICAL", "HIGH", "MEDIUM", "LOW")


class ConfigError(ValueError):
    """Raised when a configuration value is outside its allowed range."""


@dataclass(frozen=True)
class Config:
    """All analysis parameters. Validated on construction."""

    as_of: date | None = None
    window_days: int = 365
    half_life_days: float = 90
    active_days: int = 90
    bulk_commit_files: int = 50
    bulk_scope: str = "coupling"
    min_pair_commits: int = 5
    min_coupling_degree: float = 0.30
    ownership_threshold: float = 0.30
    bus_factor_fraction: float = 0.50
    tier_thresholds: tuple[float, float, float] = (0.81, 0.49, 0.25)
    risky_min_tier: str = "HIGH"
    exclude: tuple[str, ...] = ()
    no_default_excludes: bool = False
    exclude_authors: str = DEFAULT_BOT_REGEX
    keep_bots: bool = False
    anonymize: bool = False
    top: int = 20

    def __post_init__(self) -> None:
        def need(ok: bool, msg: str) -> None:
            if not ok:
                raise ConfigError(msg)

        need(self.window_days >= 7, "window_days must be >= 7")
        need(self.half_life_days > 0, "half_life_days must be > 0")
        need(self.active_days >= 1, "active_days must be >= 1")
        need(self.bulk_commit_files >= 2, "bulk_commit_files must be >= 2")
        need(self.bulk_scope in ("coupling", "all"), "bulk_scope must be 'coupling' or 'all'")
        need(self.min_pair_commits >= 1, "min_pair_commits must be >= 1")
        for name in ("min_coupling_degree", "ownership_threshold", "bus_factor_fraction"):
            need(0 < getattr(self, name) <= 1, f"{name} must be in (0, 1]")
        t1, t2, t3 = self.tier_thresholds
        need(1 >= t1 > t2 > t3 > 0, "tier_thresholds must be strictly descending values in (0, 1]")
        need(self.risky_min_tier in TIERS[:3], "risky_min_tier must be CRITICAL, HIGH or MEDIUM")
        need(self.top >= 1, "top must be >= 1")
        try:
            re.compile(self.exclude_authors)
        except re.error as exc:
            raise ConfigError(f"exclude_authors is not a valid regex: {exc}") from exc

    @property
    def excludes(self) -> tuple[str, ...]:
        """Effective path exclusion globs."""
        return (() if self.no_default_excludes else DEFAULT_EXCLUDES) + self.exclude

    @property
    def author_regex(self) -> str | None:
        """Effective author exclusion regex, or None when bots are kept."""
        return None if self.keep_bots else self.exclude_authors
