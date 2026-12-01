# Usage

## Input files
`history.csv` columns: `commit, author, timestamp, parents, is_fix, path, added, deleted`. Timestamps are ISO 8601 (converted to UTC); `added` and `deleted` are blank for binary files.
`files.csv` columns: `path, loc, indent_complexity`.
Files are read as UTF-8 (BOM and CRLF accepted) and written as UTF-8 with LF line endings.

## JSON schema (top-level keys)
`activity`, `as_of`, `authors`, `bus_factor`, `config`, `coupling`, `headline`, `hotspots`, `kpis`, `risky_files`, `warnings`. Keys are sorted; floats are rounded to 6 decimals; NaN is written as `null`.

## CSV format
`--format csv` writes the per-file table (path, loc, complexity, revisions, churn, score, tier, owners and more).

## Exit codes
0 success, 1 data, validation or git error, 2 usage error.
