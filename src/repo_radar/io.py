"""CSV loading, validation and writing."""

from pathlib import Path

import pandas as pd

HISTORY_COLUMNS = ["commit", "author", "timestamp", "parents", "is_fix", "path", "added", "deleted"]
FILES_COLUMNS = ["path", "loc", "indent_complexity"]
_TRUE = {"1", "true"}
_FALSE = {"0", "false"}


class DataError(Exception):
    """Raised for invalid input data. ``problems`` holds row-numbered messages."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems[:5]) + (" ..." if len(problems) > 5 else ""))
        self.problems = problems


def read_raw(path: str | Path) -> pd.DataFrame:
    """Read a CSV as strings (UTF-8, BOM and CRLF tolerated)."""
    p = Path(path)
    if not p.is_file():
        raise DataError([f"File not found: {p}"])
    try:
        frame = pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except pd.errors.EmptyDataError as exc:
        raise DataError([f"{p} is empty"]) from exc
    if frame.empty:
        raise DataError([f"{p} has a header but no rows"])
    return frame


def _bad_rows(mask: pd.Series, what: str, problems: list[str]) -> None:
    for idx in mask[mask].index[:20]:
        problems.append(f"line {idx + 2}: {what}")


def _int_problems(col: pd.Series, name: str, problems: list[str], blank_ok: bool) -> None:
    text = col.str.strip()
    ok = text.str.fullmatch(r"\d+")
    if blank_ok:
        ok = ok | (text == "")
    _bad_rows(~ok, f"{name} must be a non-negative integer", problems)


def validate_history_frame(raw: pd.DataFrame) -> list[str]:
    """Return row-numbered problems for a raw (string) history table."""
    missing = [c for c in HISTORY_COLUMNS if c not in raw.columns]
    if missing:
        return [f"missing required columns: {', '.join(missing)}"]
    problems: list[str] = []
    for col in ("commit", "author", "path"):
        _bad_rows(raw[col].str.strip() == "", f"{col} is empty", problems)
    stamps = pd.to_datetime(raw["timestamp"], utc=True, errors="coerce", format="ISO8601")
    _bad_rows(stamps.isna(), "timestamp is not ISO 8601", problems)
    _int_problems(raw["parents"], "parents", problems, False)
    _int_problems(raw["added"], "added", problems, True)
    _int_problems(raw["deleted"], "deleted", problems, True)
    flag = raw["is_fix"].str.strip().str.lower()
    _bad_rows(~flag.isin(_TRUE | _FALSE), "is_fix must be 0, 1, true or false", problems)
    return problems


def validate_files_frame(raw: pd.DataFrame) -> list[str]:
    """Return row-numbered problems for a raw (string) files table."""
    missing = [c for c in FILES_COLUMNS if c not in raw.columns]
    if missing:
        return [f"missing required columns: {', '.join(missing)}"]
    problems: list[str] = []
    _bad_rows(raw["path"].str.strip() == "", "path is empty", problems)
    _bad_rows(raw["path"].duplicated(keep="first"), "duplicate path", problems)
    _int_problems(raw["loc"], "loc", problems, False)
    _int_problems(raw["indent_complexity"], "indent_complexity", problems, False)
    return problems


def load_history(path: str | Path) -> pd.DataFrame:
    """Load and validate a history CSV."""
    raw = read_raw(path)
    problems = validate_history_frame(raw)
    if problems:
        raise DataError(problems)
    return pd.DataFrame(
        {
            "commit": raw["commit"].str.strip(),
            "author": raw["author"],
            "timestamp": pd.to_datetime(raw["timestamp"], utc=True, format="ISO8601"),
            "parents": raw["parents"].astype(int),
            "is_fix": raw["is_fix"].str.strip().str.lower().isin(_TRUE).astype(int),
            "path": raw["path"],
            "added": pd.to_numeric(raw["added"].replace("", None)).astype("Int64"),
            "deleted": pd.to_numeric(raw["deleted"].replace("", None)).astype("Int64"),
        }
    )


def load_files(path: str | Path) -> pd.DataFrame:
    """Load and validate a files CSV."""
    raw = read_raw(path)
    problems = validate_files_frame(raw)
    if problems:
        raise DataError(problems)
    out = raw[FILES_COLUMNS].copy()
    out["loc"] = out["loc"].astype(int)
    out["indent_complexity"] = out["indent_complexity"].astype(int)
    return out


def write_extract(history: pd.DataFrame, files: pd.DataFrame, out_dir: str | Path) -> None:
    """Write history.csv and files.csv (UTF-8, LF, no BOM)."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    h = history.copy()
    h["timestamp"] = pd.to_datetime(h["timestamp"], utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    for col in ("added", "deleted"):
        h[col] = pd.to_numeric(h[col]).astype("Int64")
    h.to_csv(target / "history.csv", index=False, lineterminator="\n", encoding="utf-8")
    files.to_csv(target / "files.csv", index=False, lineterminator="\n", encoding="utf-8")
