# repo-radar

Turn a git history into hotspots, bus factor, change coupling, ownership and activity trends in one command.

[![CI](https://github.com/kevin-vasilescu/repo-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/kevin-vasilescu/repo-radar/actions/workflows/ci.yml)
[![CodeQL](https://github.com/kevin-vasilescu/repo-radar/actions/workflows/codeql.yml/badge.svg)](https://github.com/kevin-vasilescu/repo-radar/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

## Why this exists

Code that changes often and is complex is where bugs and cost concentrate. Knowledge held by one person is a risk. Files that always change together reveal hidden dependencies. repo-radar measures all three from git history alone, with no server and no account.

## Features

- Hotspot score per file: recency-weighted revisions times indentation complexity, as percentiles, with CRITICAL, HIGH, MEDIUM and LOW tiers.
- Ownership, single-owner hotspots ("knowledge risk") and a greedy bus factor.
- Change coupling with degree, confidence in both directions and a cross-module flag.
- Per-author statistics and a monthly activity table.
- Read-only git extraction; author e-mails and commit subjects are never stored.
- Deterministic Markdown, JSON and CSV reports; `--anonymize` for sharing.

## Installation

```
pip install git+https://github.com/kevin-vasilescu/repo-radar.git
```

From source: `git clone https://github.com/kevin-vasilescu/repo-radar && cd repo-radar && pip install -e ".[dev]"`.

## Quickstart

Analyze the repository in the current directory:

```
reporadar analyze .
```

Try it on generated data (fake authors, 600 commits):

```
reporadar sample --out demo
reporadar validate demo/history.csv --files demo/files.csv
reporadar analyze demo/history.csv --files demo/files.csv --out demo/report.md
```

The first line printed by the last command (captured from a real run, seed 42):

```
Bus factor is 2 of 8 authors. 10 files are single-owner hotspots. The hottest file is src/core/engine.py (CRITICAL, 0.9878). 11 file pairs change together more than 30% of the time.
```

On the tiny hand-calculated fixture in `tests/fixtures/small`, with `--min-pair-commits 2`:

```
Bus factor is 1 of 2 authors. 0 files are single-owner hotspots. The hottest file is a.py (MEDIUM, 0.4167). 1 file pairs change together more than 30% of the time.
```

Extract CSVs from a repository, then analyze them (identical results to analyzing the repository directly):

```
reporadar extract path/to/repo --out extract
reporadar analyze extract/history.csv --files extract/files.csv
```

## Python API

```python
from repo_radar import Config, analyze, load_files, load_history

result = analyze(load_history("history.csv"), load_files("files.csv"), Config(window_days=180))
print(result.hotspots(top=5))
print(result.bus.value, result.kpis["risky_files"])
```

## Commands

| Command | Purpose |
|---|---|
| `reporadar analyze SOURCE` | Analyze a repository directory or `history.csv` (`--files`, `--format md\|json\|csv`, `--out`, thresholds) |
| `reporadar extract REPO --out DIR` | Write `history.csv` and `files.csv` |
| `reporadar validate HISTORY_CSV` | Validate inputs with row numbers |
| `reporadar sample --out DIR` | Deterministic synthetic project (`--repo` also builds a real git repository) |

Main `analyze` options: `--as-of`, `--window-days 365`, `--half-life-days 90`, `--active-days 90`, `--bulk-commit-files 50`, `--bulk-scope coupling|all`, `--min-pair-commits 5`, `--min-coupling-degree 0.3`, `--ownership-threshold 0.3`, `--bus-factor-fraction 0.5`, `--exclude GLOB`, `--no-default-excludes`, `--exclude-authors REGEX`, `--keep-bots`, `--anonymize`, `--top`. Input formats are in [docs/usage.md](docs/usage.md) and every formula is in [docs/formulas.md](docs/formulas.md).

## Privacy

Author e-mails are never read or stored and commit subjects are discarded after the bug-fix heuristic runs. File paths and author names appear in outputs unless `--anonymize` is used, so do not commit real extracts to a public repository.

## Responsible use

These metrics describe code and knowledge distribution. They are not a measure of individual productivity and must not be used to rank or evaluate people. Use them to spread knowledge and prioritize refactoring.

## Limitations

- Churn and complexity indicate risk; they do not prove defects.
- Indentation complexity is a rough, language-agnostic proxy, not cyclomatic complexity.
- Renames are not followed: a renamed file loses its history and appears as new.
- Authors are identified by the name resolved through `.mailmap`; one person under two names counts twice.
- Squash merges attribute all work to the person who merged.
- Ownership uses lines changed in the window, not surviving lines from blame.
- Bus factor is a greedy heuristic, and co-change shows correlation, not causation.
- Half-life and tier thresholds are conventions to tune; exclude generated and vendored files with `--exclude`.
- Analyze subtrees of monorepos separately; shallow clones give truncated history.
- Version 0.1.0 has no HTML or XLSX reports, no per-file drill-down command and no published benchmarks.

## Roadmap

- Rename tracking with `git log -M`.
- Blame-based ownership.
- Language-aware complexity.
- Compare two `as_of` dates for trends.
- HTML report and a GitHub Action that comments on pull requests.

## Development

```
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE).
