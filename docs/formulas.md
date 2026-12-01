# Formulas

All thresholds are compared with a tolerance of 1e-9.

## Indentation complexity
Blank lines are ignored. For each non-blank line, width = 1 per leading space + 4 per leading tab; level = width // 4. `indent_complexity` is the sum of levels, `loc` the count of non-blank lines.
Example: `def f(x):`, `    if x:`, `        return 1`, blank, `<tab>return 2` has levels 0, 1, 2, 1, so loc = 4 and complexity = 4.

## Recency weight
`weight = 0.5 ** (age_days / half_life_days)`. With half-life 90, ages 0, 90 and 180 give 1, 0.5 and 0.25, so weighted revisions = 1.75.

## Mid-rank percentile
`p = (W + 0.5 * E) / N`, where W counts strictly smaller values and E counts equal values including itself.
Example: values 10, 10, 4, 2, 1 give 0.8, 0.8, 0.5, 0.3, 0.1.

## Hotspot score and tier
`score = p(weighted_revisions) * p(indent_complexity)`, rounded to 9 decimals. Without `files.csv` the complexity factor is 0.5. Tiers: CRITICAL >= 0.81, HIGH >= 0.49, MEDIUM >= 0.25, otherwise LOW (configurable).
Example: weighted (10, 10, 4, 2, 1) with complexity (100, 300, 300, 50, 10) gives scores 0.40, 0.64, 0.40, 0.09, 0.01.

## Ownership
`share(author, file) = churn(author, file) / churn(file)`, or the share of revisions when the file has no line churn. The owner set contains authors with share >= `ownership_threshold`; if empty, the top author (ties by name).
Example: churn 60, 30, 10 gives shares 0.6, 0.3, 0.1; threshold 0.30 gives two owners.

## Bus factor (greedy heuristic)
Smallest k such that removing k authors orphans at least `bus_factor_fraction` of files; a file is orphaned when its owner set is a subset of the removed authors. Each step removes the author orphaning the most additional files (ties: higher churn, then name). This is a heuristic, not an exact minimum.
Example: ten files with owner sets {A},{A},{A},{A,B},{B},{B},{C},{C,B},{C},{D} orphan 0.3, 0.6, 0.9 after removing A, B, C.

## Change coupling
Over non-bulk window commits: `degree = pair / ((rev_a + rev_b) / 2)` and confidence a-to-b = `pair / rev_a`. Pairs need `pair >= min_pair_commits` and `degree >= min_coupling_degree`.
Example: rev a = 5, rev b = 4, pair = 3 gives degree 3 / 4.5 = 0.666667.
