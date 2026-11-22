"""Dagster wiring tests. Needs the dbt manifest: run `cd transform && dbt parse` first."""
from pathlib import Path

import dagster as dg
import pytest

MANIFEST = Path(__file__).resolve().parents[1] / "transform" / "target" / "manifest.json"
pytestmark = pytest.mark.skipif(not MANIFEST.exists(), reason="run `dbt parse` in transform/ first")


def test_bronze_feeds_dbt_staging_models():
    from orchestration.definitions import defs
    graph = defs.resolve_asset_graph()
    for table in ["eia_zone_demand", "eia_grid_hourly", "eia_fuel_mix"]:
        node = graph.get(dg.AssetKey(["silver", f"stg_eia__{table.removeprefix('eia_')}"]))
        assert dg.AssetKey(["bronze", table]) in node.parent_keys


def test_dbt_tests_are_asset_checks():
    from orchestration.definitions import defs
    assert len(list(defs.resolve_asset_graph().asset_check_keys)) >= 30


def test_daily_job_and_schedule_exist():
    from orchestration.definitions import defs
    assert defs.resolve_job_def("daily_refresh") is not None
    assert defs.resolve_schedule_def("daily_refresh_schedule").cron_schedule == "23 11 * * *"


def test_bronze_asset_passes_backfill_config(monkeypatch):
    from ingest import run as ingest
    from orchestration.definitions import bronze_layer

    calls = {}

    def fake_run(start=None, end=None, sources=("eia", "weather")):
        calls["args"] = (start, end)
        return {t: {"loaded_through": "2021-02-28T23:00:00+00:00", "last_run_inserted": 10,
                    "last_run_updated": 0} for t in
                ["eia_zone_demand", "eia_grid_hourly", "eia_fuel_mix", "weather_hourly"]}

    monkeypatch.setattr(ingest, "run", fake_run)
    result = dg.materialize(
        [bronze_layer],
        run_config={"ops": {"bronze_layer": {"config": {"start": "2021-02-01", "end": "2021-02-28"}}}},
    )
    assert result.success
    assert str(calls["args"][0]) == "2021-02-01" and str(calls["args"][1]) == "2021-02-28"
    mats = result.asset_materializations_for_node("bronze_layer")
    assert len(mats) == 4
    assert mats[0].metadata["rows_inserted"].value == 10
