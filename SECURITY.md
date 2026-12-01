# Security policy

## Reporting a vulnerability

Please open a private security advisory through the repository's Security tab. Do not post exploit details in public issues.

## Data handling

repo-radar reads git history with read-only commands (`log`, `ls-tree`, `cat-file`, `rev-parse`). It never reads or stores author e-mail addresses or commit subjects. The CSV files and reports it writes contain file paths and author names (unless `--anonymize` is used). Do not commit extracts of private repositories to a public repository.
