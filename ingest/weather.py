"""Extract hourly historical weather for each ERCOT zone from the Open-Meteo archive."""
import logging
from datetime import date

import pandas as pd

from ingest.config import WEATHER_URL, WEATHER_VARS, ZONES
from ingest.http import get_json

log = logging.getLogger(__name__)


def build_params(start: date, end: date) -> dict:
    return {
        "latitude": ",".join(str(z["lat"]) for z in ZONES.values()),
        "longitude": ",".join(str(z["lon"]) for z in ZONES.values()),
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "hourly": ",".join(WEATHER_VARS),
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
    }


def normalize(payload, zone_codes: list[str]) -> pd.DataFrame:
    """Open-Meteo returns one object per location, in request order."""
    locations = payload if isinstance(payload, list) else [payload]
    frames = []
    for zone, loc in zip(zone_codes, locations):
        hourly = loc["hourly"]
        df = pd.DataFrame(hourly)
        df["zone"] = zone
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df["period"] = pd.to_datetime(df.pop("time"), utc=True)
    return df[["period", "zone", *WEATHER_VARS]]


def fetch(start: date, end: date) -> pd.DataFrame:
    payload = get_json(WEATHER_URL, build_params(start, end), timeout=300)
    df = normalize(payload, list(ZONES))
    # the archive returns trailing empty hours for days it doesn't have yet
    df = df.dropna(subset=["temperature_2m"])
    log.info("  %-16s %s -> %s: %7s rows", "weather_hourly", start, end, f"{len(df):,}")
    return df
