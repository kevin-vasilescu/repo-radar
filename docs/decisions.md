# Decisions

## Sample project size
- Context: the specification asks for about 50 files and bulk commits touching 80 or more files.
- Decision: the sample project has 82 live files (plus 2 deleted legacy files).
- Consequence: bulk formatting commits can touch 80 or more files.

## Bot authors in the sample repository
- Context: `extract` excludes bots by default, so `extract` of the sample repository has fewer rows than the synthetic `history.csv`.
- Decision: the round-trip test reads the repository without bot exclusion.
- Consequence: both paths yield identical rows apart from commit ids.

## Author statistics scope
- Context: the specification does not say whether per-author tables use the current-file filter.
- Decision: author statistics use all post-filter window rows; ownership counts use the file population.
- Consequence: author totals can exceed file totals when files were deleted.

## CI scope
- Context: the project was built in an environment without network access, so ruff, mypy, coverage and the Hypothesis tests were not run there.
- Decision: CI runs pytest on Python 3.11 to 3.13 on Linux, plus build, pip-audit and dogfood jobs. Lint, type and coverage gates and Windows and macOS jobs are not enabled yet. GitHub Action major versions are not verified against the latest releases.
- Consequence: Hypothesis tests run for the first time in CI and may need fixes.

## Scope of version 0.1.0
- Context: the specification defines P0, P1 and P2 tiers.
- Decision: 0.1.0 ships the P0 tier plus `sample --repo`. The `file` command, HTML and XLSX reports, benchmarks, live demo and repository hygiene settings are not part of this release.
- Consequence: `--format` accepts `md`, `json` and `csv`.
