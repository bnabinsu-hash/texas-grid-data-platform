"""
Bronze layer: raw API rows stored as Parquet, partitioned by year and month.

    data/bronze/<dataset>/year=2024/month=07.parquet

Writes are UPSERTS: rows are matched on their key columns, unchanged rows keep
their original `_ingested_at`, revised rows replace the old value. Re-running a
load for the same period therefore never creates duplicates (idempotent).
"""
import json
import logging
from datetime import datetime, timezone

import pandas as pd

from ingest.config import BRONZE, STATE_FILE

log = logging.getLogger(__name__)


def partition_path(dataset: str, year: int, month: int):
    return BRONZE / dataset / f"year={year}" / f"month={month:02d}.parquet"


def upsert(dataset: str, df: pd.DataFrame, keys: list[str]) -> dict[str, int]:
    """Merge new rows into the month partitions they belong to."""
    if df.empty:
        return {"inserted": 0, "updated": 0}
    df = df.copy()
    df["_ingested_at"] = datetime.now(timezone.utc).replace(microsecond=0)
    key_cols = ["period", *keys]
    value_cols = [c for c in df.columns if c not in key_cols and c != "_ingested_at"]
    stats = {"inserted": 0, "updated": 0}

    for (year, month), new in df.groupby([df["period"].dt.year, df["period"].dt.month]):
        path = partition_path(dataset, year, month)
        if path.exists():
            old = pd.read_parquet(path)
            merged = new.merge(old[key_cols + value_cols], on=key_cols, how="left",
                               suffixes=("", "_old"), indicator=True)
            is_new = merged["_merge"] == "left_only"
            changed = pd.Series(False, index=merged.index)
            for col in value_cols:  # compare as text so NaN/None/NA all count as equal
                changed |= merged[col].astype(str) != merged[f"{col}_old"].astype(str)
            keep = is_new | (changed & ~is_new)
            stats["inserted"] += int(is_new.sum())
            stats["updated"] += int((changed & ~is_new).sum())
            new = new[keep.values]
            combined = pd.concat([old, new], ignore_index=True)
        else:
            stats["inserted"] += len(new)
            combined = new
        combined = (combined.drop_duplicates(subset=key_cols, keep="last")
                    .sort_values(key_cols).reset_index(drop=True))
        path.parent.mkdir(parents=True, exist_ok=True)
        combined.to_parquet(path, index=False, compression="zstd")
    return stats


def read_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {}


def write_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def max_period(dataset: str) -> pd.Timestamp | None:
    files = sorted((BRONZE / dataset).glob("year=*/month=*.parquet"))
    if not files:
        return None
    return pd.read_parquet(files[-1], columns=["period"])["period"].max()
