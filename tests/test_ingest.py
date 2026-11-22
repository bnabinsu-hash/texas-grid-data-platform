"""Offline tests for the ingestion layer - no network or API key needed."""
from datetime import date, datetime, timezone

import pandas as pd
import pytest

from ingest import bronze, eia, run, weather


@pytest.fixture
def lake(tmp_path, monkeypatch):
    """Point the bronze layer at a temporary folder."""
    monkeypatch.setattr(bronze, "BRONZE", tmp_path / "bronze")
    monkeypatch.setattr(bronze, "STATE_FILE", tmp_path / "bronze" / "_state.json")
    return tmp_path / "bronze"


def zone_rows(hours, value=100.0, zone="COAS"):
    return pd.DataFrame({
        "period": pd.to_datetime(hours, utc=True),
        "subba": zone, "subba_name": "Coast", "value": value,
    })


# ---------------------------------------------------------------- EIA parsing

def test_eia_normalize_parses_period_and_value():
    rows = [{"period": "2024-07-01T15", "subba": "NCEN", "subba-name": "North Central",
             "parent": "ERCO", "value": "23456", "value-units": "megawatthours"}]
    df = eia.normalize(rows)
    assert "subba_name" in df.columns
    assert df["period"].iloc[0] == pd.Timestamp("2024-07-01 15:00", tz="UTC")
    assert df["value"].iloc[0] == 23456.0


def test_eia_params_include_facets_sorting_and_paging(monkeypatch):
    monkeypatch.setenv("EIA_API_KEY", "test-key")
    p = eia.build_params("eia_grid_hourly", datetime(2024, 1, 1), datetime(2024, 1, 31, 23), 5000)
    assert p["facets[type][]"] == ["D", "DF", "NG", "TI"]
    assert p["start"] == "2024-01-01T00" and p["end"] == "2024-01-31T23"
    assert p["offset"] == 5000 and p["length"] == 5000
    assert p["sort[1][column]"] == "type"


def test_missing_api_key_fails_clearly(monkeypatch):
    monkeypatch.delenv("EIA_API_KEY", raising=False)
    with pytest.raises(Exception, match="EIA_API_KEY"):
        eia.api_key()


# ---------------------------------------------------------------- weather parsing

def test_weather_normalize_maps_locations_to_zones():
    hourly = {"time": ["2024-01-01T00:00"], "temperature_2m": [50.0]}
    for v in weather.WEATHER_VARS[1:]:
        hourly[v] = [1.0]
    payload = [{"hourly": hourly}, {"hourly": {**hourly, "temperature_2m": [70.0]}}]
    df = weather.normalize(payload, ["COAS", "FWES"])
    assert df["zone"].tolist() == ["COAS", "FWES"]
    assert df["temperature_2m"].tolist() == [50.0, 70.0]
    assert str(df["period"].dt.tz) == "UTC"


# ---------------------------------------------------------------- bronze upsert

def test_upsert_is_idempotent(lake):
    df = zone_rows(["2024-01-31 22:00", "2024-01-31 23:00", "2024-02-01 00:00"])
    first = bronze.upsert("eia_zone_demand", df, ["subba"])
    second = bronze.upsert("eia_zone_demand", df, ["subba"])
    assert first == {"inserted": 3, "updated": 0}
    assert second == {"inserted": 0, "updated": 0}
    jan = pd.read_parquet(bronze.partition_path("eia_zone_demand", 2024, 1))
    feb = pd.read_parquet(bronze.partition_path("eia_zone_demand", 2024, 2))
    assert len(jan) == 2 and len(feb) == 1


def test_upsert_applies_revisions_and_keeps_unchanged_timestamps(lake):
    bronze.upsert("eia_zone_demand", zone_rows(["2024-03-01 00:00", "2024-03-01 01:00"]), ["subba"])
    before = pd.read_parquet(bronze.partition_path("eia_zone_demand", 2024, 3))
    revised = zone_rows(["2024-03-01 00:00", "2024-03-01 01:00"], value=[100.0, 150.0])
    stats = bronze.upsert("eia_zone_demand", revised, ["subba"])
    after = pd.read_parquet(bronze.partition_path("eia_zone_demand", 2024, 3))
    assert stats == {"inserted": 0, "updated": 1}
    assert after["value"].tolist() == [100.0, 150.0]
    assert after["_ingested_at"].iloc[0] == before["_ingested_at"].iloc[0]


def test_max_period(lake):
    bronze.upsert("eia_zone_demand", zone_rows(["2024-05-01 00:00", "2024-06-15 07:00"]), ["subba"])
    assert bronze.max_period("eia_zone_demand") == pd.Timestamp("2024-06-15 07:00", tz="UTC")


# ---------------------------------------------------------------- windows

def test_month_chunks_cover_range_without_gaps():
    chunks = list(run.month_chunks(datetime(2024, 1, 15, 5, tzinfo=timezone.utc),
                                   datetime(2024, 3, 2, 10, tzinfo=timezone.utc)))
    assert [(a.month, a.day, b.month, b.day, b.hour) for a, b in chunks] == [
        (1, 15, 1, 31, 23), (2, 1, 2, 29, 23), (3, 1, 3, 2, 10)]


def test_incremental_window_rewinds_for_revisions():
    now = datetime(2026, 11, 22, 13, 30, tzinfo=timezone.utc)
    state = {"eia_zone_demand": {"loaded_through": "2026-11-22T10:00:00+00:00"}}
    s, e = run.window("eia_zone_demand", state, None, None, now)
    assert s == datetime(2026, 11, 19, 10, tzinfo=timezone.utc)
    assert e == datetime(2026, 11, 22, 13, tzinfo=timezone.utc)


def test_empty_lake_starts_from_history_start():
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    s, _ = run.window("eia_fuel_mix", {}, None, None, now)
    assert s.date() == run.HISTORY_START


def test_backfill_window_uses_given_dates():
    now = datetime(2026, 11, 22, tzinfo=timezone.utc)
    s, e = run.window("eia_fuel_mix", {}, date(2021, 2, 1), date(2021, 2, 28), now)
    assert (s, e) == (datetime(2021, 2, 1, 0, tzinfo=timezone.utc),
                      datetime(2021, 2, 28, 23, tzinfo=timezone.utc))


def test_full_incremental_run_with_fake_sources(lake, monkeypatch):
    """End to end: fake API responses -> bronze files + state watermark."""
    def fake_eia(dataset, s, e):
        hours = pd.date_range(s, e, freq="h")
        key = run.EIA_DATASETS[dataset]["keys"][0]
        return pd.DataFrame({"period": hours, key: "X", "value": 1.0})

    def fake_weather(s, e):
        hours = pd.date_range(pd.Timestamp(s, tz="UTC"), pd.Timestamp(e, tz="UTC") + pd.Timedelta(hours=23), freq="h")
        return pd.DataFrame({"period": hours, "zone": "COAS", "temperature_2m": 70.0})

    monkeypatch.setattr(run, "HISTORY_START", date(2026, 11, 1))
    monkeypatch.setattr(eia, "fetch", fake_eia)
    monkeypatch.setattr(weather, "fetch", fake_weather)
    state = run.run()
    assert set(state) == {"eia_zone_demand", "eia_grid_hourly", "eia_fuel_mix", "weather_hourly"}
    assert all(v["last_run_inserted"] > 0 for v in state.values())
    again = run.run()   # second run only re-reads the revision window -> nothing new
    assert all(v["last_run_inserted"] == 0 for v in again.values())
