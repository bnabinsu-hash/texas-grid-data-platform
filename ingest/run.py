"""
Load data into the bronze layer.

    python -m ingest.run                                  # incremental: from each dataset's
                                                          # watermark (minus a revision window) to now
    python -m ingest.run --start 2021-02-01 --end 2021-03-01   # backfill a date range
    python -m ingest.run --sources weather                # only some sources

Incremental runs read the watermark (latest loaded hour) per dataset from
data/bronze/_state.json, so a daily schedule only fetches new hours.
"""
import argparse
import logging
from datetime import date, datetime, time, timedelta, timezone

import pandas as pd

from ingest import bronze, eia, weather
from ingest.config import (EIA_DATASETS, HISTORY_START, REVISION_LOOKBACK_DAYS,
                           WEATHER_DATASET, WEATHER_LAG_DAYS)

log = logging.getLogger("ingest")


def month_chunks(start: datetime, end: datetime):
    """Split [start, end] into calendar-month windows."""
    cur = start
    while cur <= end:
        nxt = (cur.replace(day=1, hour=0) + timedelta(days=32)).replace(day=1)
        yield cur, min(end, nxt - timedelta(hours=1))
        cur = nxt


def year_chunks(start: date, end: date):
    cur = start
    while cur <= end:
        yield cur, min(end, date(cur.year, 12, 31))
        cur = date(cur.year + 1, 1, 1)


def window(dataset: str, state: dict, start: date | None, end: date | None, now: datetime):
    """Decide which hours to load for one dataset."""
    if start:                                   # explicit backfill
        s = datetime.combine(start, time(0), timezone.utc)
    else:
        watermark = state.get(dataset, {}).get("loaded_through")
        if watermark:
            s = pd.Timestamp(watermark).to_pydatetime() - timedelta(days=REVISION_LOOKBACK_DAYS)
        else:
            s = datetime.combine(HISTORY_START, time(0), timezone.utc)
    e = datetime.combine(end, time(23), timezone.utc) if end else now
    return s.replace(minute=0, second=0, microsecond=0), e.replace(minute=0, second=0, microsecond=0)


def load_eia(dataset: str, s: datetime, e: datetime, state: dict) -> None:
    keys = EIA_DATASETS[dataset]["keys"]
    totals = {"inserted": 0, "updated": 0}
    for cs, ce in month_chunks(s, e):
        df = eia.fetch(dataset, cs, ce)
        for k, v in bronze.upsert(dataset, df, keys).items():
            totals[k] += v
    finish(dataset, state, totals)


def load_weather(s: datetime, e: datetime, now: datetime, state: dict) -> None:
    last_available = (now - timedelta(days=WEATHER_LAG_DAYS)).date()
    end_day = min(e.date(), last_available)
    totals = {"inserted": 0, "updated": 0}
    for cs, ce in year_chunks(s.date(), end_day):
        df = weather.fetch(cs, ce)
        for k, v in bronze.upsert(WEATHER_DATASET, df, ["zone"]).items():
            totals[k] += v
    finish(WEATHER_DATASET, state, totals)


def finish(dataset: str, state: dict, totals: dict) -> None:
    latest = bronze.max_period(dataset)
    state[dataset] = {
        "loaded_through": latest.isoformat() if latest is not None else None,
        "last_run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "last_run_inserted": totals["inserted"],
        "last_run_updated": totals["updated"],
    }
    bronze.write_state(state)
    log.info("%s: +%s new, %s revised rows; loaded through %s",
             dataset, f"{totals['inserted']:,}", f"{totals['updated']:,}", state[dataset]["loaded_through"])


def run(start: date | None = None, end: date | None = None, sources=("eia", "weather")) -> dict:
    now = datetime.now(timezone.utc)
    state = bronze.read_state()
    if "eia" in sources:
        for dataset in EIA_DATASETS:
            s, e = window(dataset, state, start, end, now)
            log.info("=== %s: %s -> %s ===", dataset, s, e)
            load_eia(dataset, s, e, state)
    if "weather" in sources:
        s, e = window(WEATHER_DATASET, state, start, end, now)
        log.info("=== %s: %s -> %s ===", WEATHER_DATASET, s, e)
        load_weather(s, e, now, state)
    return state


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-5s %(message)s",
                        datefmt="%H:%M:%S")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=date.fromisoformat, help="backfill start date (YYYY-MM-DD)")
    p.add_argument("--end", type=date.fromisoformat, help="backfill end date (YYYY-MM-DD)")
    p.add_argument("--sources", nargs="+", choices=["eia", "weather"], default=["eia", "weather"])
    a = p.parse_args()
    run(a.start, a.end, tuple(a.sources))


if __name__ == "__main__":
    main()
