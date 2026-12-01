"""repo-radar: hotspots, bus factor, change coupling and ownership from git history."""

from repo_radar.analysis import RadarResult, analyze
from repo_radar.anonymize import anonymize_authors
from repo_radar.config import Config
from repo_radar.coupling import coupling_pairs
from repo_radar.fixes import fix_commit
from repo_radar.globs import matches
from repo_radar.hotspots import mid_rank_percentiles, recency_weight
from repo_radar.io import load_files, load_history, write_extract
from repo_radar.ownership import bus_factor
from repo_radar.tree import indent_complexity

__version__ = "0.1.0"
__all__ = [
    "Config", "RadarResult", "analyze", "anonymize_authors", "bus_factor", "coupling_pairs",
    "fix_commit", "indent_complexity", "load_files", "load_history", "matches",
    "mid_rank_percentiles", "recency_weight", "write_extract",
]  # fmt: skip
