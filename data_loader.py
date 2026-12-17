"""Load and clean the raw broker price file.

Cleaning policy (also documented in the README and docs/AUDIT.md):
- Accept exactly the three date formats present in the file:
  YYYY-MM-DD, DD-MM-YYYY and MM/DD/YYYY, each parsed with its own
  explicit format (pandas never guesses). The audit proved the rule:
  dash dates have first part up to 31 and second part never above 12
  (DD-MM-YYYY); slash dates are the reverse (MM/DD/YYYY).
- Remove duplicate (symbol, date) rows, keeping the most complete copy.
- Drop rows whose OHLC values are missing or impossible (non-positive
  prices, high < low, or open/close outside the low-high range). No
  prices are invented or forward-filled.
- Keep rows with missing volume (volume is not used by the strategy),
  but strip thousand separators so the column is numeric.
- Return rows sorted by symbol and date.
"""

import re
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ["symbol", "date", "open", "high", "low", "close", "volume"]
DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y")
PRICE_COLUMNS = ["open", "high", "low", "close"]

_DATE_PATTERNS = {
    "YYYY-MM-DD": re.compile(r"^\d{4}-\d{2}-\d{2}$"),
    "DD-MM-YYYY": re.compile(r"^\d{2}-\d{2}-\d{4}$"),
    "MM/DD/YYYY": re.compile(r"^\d{2}/\d{2}/\d{4}$"),
}


def _parse_dates(raw_dates: pd.Series) -> pd.Series:
    """Parse each supported date format in turn; leave failures as NaT."""
    parsed = pd.Series(pd.NaT, index=raw_dates.index, dtype="datetime64[ns]")
    for fmt in DATE_FORMATS:
        missing = parsed.isna()
        if not missing.any():
            break
        parsed.loc[missing] = pd.to_datetime(
            raw_dates.loc[missing], format=fmt, errors="coerce"
        )
    return parsed


def _audit_raw(df: pd.DataFrame) -> dict:
    """Count quality issues in the raw frame before any row is dropped.

    ``df`` already has parsed dates and numeric columns but still holds
    every raw row in file order.
    """
    format_counts = {
        name: int(df["_date_text"].str.match(pattern).sum())
        for name, pattern in _DATE_PATTERNS.items()
    }
    # Adjacent same-symbol rows going backwards in time (file is shuffled).
    inversions = 0
    for _, group in df.groupby("symbol", sort=False):
        inversions += int((group["date"].diff().dt.days < 0).sum())

    duplicate_mask = df.duplicated(subset=["symbol", "date"], keep=False)
    duplicate_groups = df.loc[duplicate_mask].groupby(["symbol", "date"])
    conflicting_groups = sum(
        1
        for _, group in duplicate_groups
        if group[PRICE_COLUMNS].drop_duplicates().shape[0] > 1
    )

    close = df["close"]
    return {
        "date_format_counts": format_counts,
        "unsorted_adjacent_inversions": inversions,
        "exact_duplicate_rows": int(
            df.duplicated(subset=REQUIRED_COLUMNS, keep="first").sum()
        ),
        "duplicate_symbol_date_groups": int(duplicate_groups.ngroups),
        "conflicting_duplicate_groups": int(conflicting_groups),
        "missing_close_rows": int(close.isna().sum()),
        "missing_volume_rows": int(df["volume"].isna().sum()),
        "zero_close_rows": int((close == 0).sum()),
        "negative_close_rows": int((close < 0).sum()),
        "close_outside_low_high_rows": int(
            ((close < df["low"]) | (close > df["high"])).sum()
        ),
        "volume_with_commas_rows": int(
            df["_volume_text"].str.contains(",", na=False).sum()
        ),
        "weekend_rows": int((df["date"].dt.day_of_week >= 5).sum()),
    }


def load_prices(path: str | Path) -> pd.DataFrame:
    """Read the raw CSV at *path* and return a clean DataFrame.

    The returned frame has columns symbol, date, open, high, low, close,
    volume with proper dtypes, sorted by symbol then date. A summary of
    what was removed is attached as ``df.attrs["cleaning_report"]``.
    """
    raw = pd.read_csv(path, dtype=str)
    raw.columns = [str(c).strip().lower() for c in raw.columns]

    missing_columns = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing_columns:
        raise ValueError(f"Input file is missing columns: {missing_columns}")

    df = raw[REQUIRED_COLUMNS].copy()
    raw_rows = len(df)

    df["symbol"] = df["symbol"].str.strip().str.upper()
    df["_date_text"] = df["date"].str.strip()
    df["_volume_text"] = df["volume"]
    df["date"] = _parse_dates(df["_date_text"])

    for column in PRICE_COLUMNS + ["volume"]:
        cleaned = df[column].str.replace(",", "", regex=False).str.strip()
        df[column] = pd.to_numeric(cleaned, errors="coerce")

    audit = _audit_raw(df)

    # Rows without a symbol or a parseable date cannot be used at all.
    unusable = df["symbol"].isna() | (df["symbol"] == "") | df["date"].isna()
    rows_dropped_unparseable = int(unusable.sum())
    df = df.loc[~unusable].copy()

    # De-duplicate on (symbol, date). Sorting by completeness first means
    # that when copies differ (e.g. one is missing volume) the fuller
    # copy survives.
    df["_completeness"] = df[PRICE_COLUMNS + ["volume"]].notna().sum(axis=1)
    df = df.sort_values(
        ["symbol", "date", "_completeness"],
        ascending=[True, True, False],
        kind="mergesort",
    )
    before_dedupe = len(df)
    df = df.drop_duplicates(subset=["symbol", "date"], keep="first")
    duplicate_rows_removed = before_dedupe - len(df)
    df = df.drop(columns=["_completeness", "_date_text", "_volume_text"])

    # Drop rows with missing or impossible prices. This removes blank
    # closes, zero/negative closes and closes far outside the day's
    # low-high range instead of guessing a replacement price.
    invalid_ohlc = (
        df[PRICE_COLUMNS].isna().any(axis=1)
        | (df[PRICE_COLUMNS] <= 0).any(axis=1)
        | (df["high"] < df["low"])
        | (df["open"] < df["low"])
        | (df["open"] > df["high"])
        | (df["close"] < df["low"])
        | (df["close"] > df["high"])
    )
    rows_dropped_invalid_ohlc = int(invalid_ohlc.sum())
    df = df.loc[~invalid_ohlc].copy()

    # Volume is informational only: keep the row, blank out bad values.
    df.loc[df["volume"] < 0, "volume"] = pd.NA
    df["volume"] = df["volume"].astype("Float64")

    df = df.sort_values(["symbol", "date"], kind="mergesort").reset_index(drop=True)

    if df.empty:
        raise ValueError("No usable rows remain after cleaning.")

    df.attrs["cleaning_report"] = {
        "raw_rows": raw_rows,
        **audit,
        "rows_dropped_unparseable": rows_dropped_unparseable,
        "duplicate_rows_removed": int(duplicate_rows_removed),
        "rows_dropped_invalid_ohlc": rows_dropped_invalid_ohlc,
        "rows_with_missing_volume_kept": int(df["volume"].isna().sum()),
        "clean_rows": len(df),
        "clean_rows_per_symbol": {
            str(symbol): int(count)
            for symbol, count in df.groupby("symbol").size().items()
        },
        "symbols": sorted(df["symbol"].unique().tolist()),
        "start_date": df["date"].min().strftime("%Y-%m-%d"),
        "end_date": df["date"].max().strftime("%Y-%m-%d"),
    }
    return df
