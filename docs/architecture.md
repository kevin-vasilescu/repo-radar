# Architecture

## Data flow

1. `extract` reads a git repository (read-only) and writes `history.csv` (one row per changed file per commit) and `files.csv` (one row per text file in the tree with `loc` and `indent_complexity`).
2. `analyze` takes a repository directory (it extracts in memory) or a `history.csv` path (plus optional `--files`). The analysis is pure and deterministic; analyzing a repository and its extracted CSVs gives identical JSON (see `tests/test_pipeline.py::test_cli_end_to_end`).

## Pipeline order (`analysis.py`)

1. Drop rows after `as_of`, rows of excluded authors, rows of excluded paths, rows of merge commits (parents >= 2) and later duplicates of the same (commit, path). Commits whose rows disagree on author, timestamp, parents or is_fix take the first row's values (rows are sorted by commit, path first).
2. Whole-history `first_change` and `last_change` per path come from the remaining rows.
3. Keep rows whose commit date `d` satisfies `as_of - window_days < d <= as_of`.
4. Per window commit: `k` = changed paths; the commit is bulk when `k > bulk_commit_files`.
5. When `files.csv` is given, file-level outputs use only paths listed there; other window paths are counted as deleted or renamed. Commit-level KPIs, author statistics and activity use all post-filter window rows.
6. File statistics, hotspots, ownership, bus factor, coupling, authors, activity and KPIs.

## Observed raw git log format

Command: `git log --no-renames --numstat -z --format=%x1e%H%x1f%aN%x1f%aI%x1f%P%x1f%s <ref> --`

Each commit starts with byte 0x1e, then `hash 0x1f author 0x1f iso-date 0x1f parents 0x1f subject`, terminated by NUL. Commits with changes continue with a newline and NUL-terminated entries `added TAB deleted TAB path`; binary files show `-` for both counts. Commits without changes (empty commits, merges without `-m`) have no entries. Parsing splits the stream on 0x1e incrementally.
