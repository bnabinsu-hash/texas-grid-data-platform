"""Settings for the ingestion layer."""
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRONZE = ROOT / "data" / "bronze"
STATE_FILE = BRONZE / "_state.json"

# First hour of history to load on an empty lake (covers Winter Storm Uri, Feb 2021)
HISTORY_START = date(2019, 1, 1)

# EIA revises recent hours for a few days, so every incremental run re-reads this window
REVISION_LOOKBACK_DAYS = 3

# Open-Meteo's historical archive lags real time by about 5 days
WEATHER_LAG_DAYS = 6

# ERCOT weather zones (EIA "sub-balancing authorities") and a representative city in each
ZONES = {
    "COAS": {"name": "Coast",         "city": "Houston",        "lat": 29.76, "lon": -95.37},
    "EAST": {"name": "East",          "city": "Tyler",          "lat": 32.35, "lon": -95.30},
    "FWES": {"name": "Far West",      "city": "Midland",        "lat": 31.99, "lon": -102.08},
    "NCEN": {"name": "North Central", "city": "Dallas",         "lat": 32.78, "lon": -96.80},
    "NRTH": {"name": "North",         "city": "Wichita Falls",  "lat": 33.91, "lon": -98.49},
    "SCEN": {"name": "South Central", "city": "Austin",         "lat": 30.27, "lon": -97.74},
    "SOUT": {"name": "Southern",      "city": "Corpus Christi", "lat": 27.80, "lon": -97.40},
    "WEST": {"name": "West",          "city": "Abilene",        "lat": 32.45, "lon": -99.73},
}

# EIA API v2 datasets. `keys` uniquely identify a row together with `period`.
EIA_BASE = "https://api.eia.gov/v2/electricity/rto"
EIA_DATASETS = {
    "eia_zone_demand": {
        "route": "region-sub-ba-data",
        "facets": {"parent": ["ERCO"]},
        "keys": ["subba"],
        "description": "Hourly demand (MWh) for each ERCOT weather zone",
    },
    "eia_grid_hourly": {
        "route": "region-data",
        "facets": {"respondent": ["ERCO"], "type": ["D", "DF", "NG", "TI"]},
        "keys": ["type"],
        "description": "ERCOT-wide demand, day-ahead demand forecast, net generation, interchange",
    },
    "eia_fuel_mix": {
        "route": "fuel-type-data",
        "facets": {"respondent": ["ERCO"]},
        "keys": ["fueltype"],
        "description": "ERCOT hourly net generation by fuel type",
    },
}

WEATHER_DATASET = "weather_hourly"
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
WEATHER_VARS = [
    "temperature_2m", "apparent_temperature", "relative_humidity_2m",
    "precipitation", "wind_speed_10m", "cloud_cover", "shortwave_radiation",
]
