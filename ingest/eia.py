"""Extract hourly ERCOT data from the EIA Open Data API (v2)."""
import logging
import os
import time
from datetime import datetime

import pandas as pd

from ingest.config import EIA_BASE, EIA_DATASETS
from ingest.http import FetchError, get_json

log = logging.getLogger(__name__)
PAGE_SIZE = 5000            # EIA's maximum rows per request


def api_key() -> str:
    key = os.environ.get("EIA_API_KEY", "").strip()
    if not key:
        raise FetchError("EIA_API_KEY is not set - add it as a repository secret or env variable")
    return key


def build_params(dataset: str, start: datetime, end: datetime, offset: int) -> dict:
    spec = EIA_DATASETS[dataset]
    params = {
        "api_key": api_key(),
        "frequency": "hourly",          # hourly periods are in UTC
        "data[0]": "value",
        "start": start.strftime("%Y-%m-%dT%H"),
        "end": end.strftime("%Y-%m-%dT%H"),
        "sort[0][column]": "period",
        "sort[0][direction]": "asc",
        "offset": offset,
        "length": PAGE_SIZE,
    }
    for i, key in enumerate(spec["keys"]):
        params[f"sort[{i + 1}][column]"] = key
        params[f"sort[{i + 1}][direction]"] = "asc"
    for facet, values in spec["facets"].items():
        params[f"facets[{facet}][]"] = values
    return params


def normalize(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df.columns = [c.replace("-", "_") for c in df.columns]
    df["period"] = pd.to_datetime(df["period"], format="%Y-%m-%dT%H", utc=True)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df


def fetch(dataset: str, start: datetime, end: datetime) -> pd.DataFrame:
    """Fetch every row for one dataset between start and end (inclusive, UTC hours)."""
    url = f"{EIA_BASE}/{EIA_DATASETS[dataset]['route']}/data/"
    rows, offset = [], 0
    while True:
        payload = get_json(url, build_params(dataset, start, end, offset))
        if "error" in payload:
            raise FetchError(f"EIA error for {dataset}: {payload['error']}")
        response = payload["response"]
        page = response.get("data", [])
        rows.extend(page)
        total = int(response.get("total", 0))
        offset += len(page)
        if not page or offset >= total:
            break
        time.sleep(0.25)
    df = normalize(rows)
    log.info("  %-16s %s -> %s: %7s rows", dataset, f"{start:%Y-%m-%d}", f"{end:%Y-%m-%d}", f"{len(df):,}")
    return df
