"""
Dagster definitions: the whole platform as one asset graph.

    bronze/eia_zone_demand ┐
    bronze/eia_grid_hourly ├─> dbt staging (silver) ─> dbt marts (gold)
    bronze/eia_fuel_mix    │
    bronze/weather_hourly  ┘

Run the UI locally:   dagster dev -m orchestration.definitions
Daily refresh (CLI):  dagster job execute -m orchestration.definitions -j daily_refresh
Backfill a range:     dagster job execute -m orchestration.definitions -j daily_refresh \
                          -c orchestration/backfill_example.yaml

Every dbt test becomes a Dagster asset check, so a failing data test stops
downstream models and shows up in the UI.
"""
import os
import sys
from datetime import date
from pathlib import Path

import dagster as dg
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# Import at load time: Dagster only puts the project on sys.path while it loads
# this module, so an import inside a step's subprocess would fail.
from ingest import run as ingest  # noqa: E402
os.environ.setdefault("BRONZE_PATH", str(ROOT / "data" / "bronze"))
os.environ.setdefault("WAREHOUSE_PATH", str(ROOT / "data" / "warehouse" / "grid.duckdb"))
Path(os.environ["WAREHOUSE_PATH"]).parent.mkdir(parents=True, exist_ok=True)

dbt_project = DbtProject(project_dir=ROOT / "transform", profiles_dir=ROOT / "transform")
dbt_project.prepare_if_dev()     # builds the dbt manifest when running `dagster dev`

BRONZE_TABLES = {
    "eia_zone_demand": "Hourly demand for each ERCOT weather zone (EIA)",
    "eia_grid_hourly": "ERCOT demand, day-ahead forecast, net generation, interchange (EIA)",
    "eia_fuel_mix": "ERCOT hourly generation by fuel (EIA)",
    "weather_hourly": "Hourly weather for each zone's representative city (Open-Meteo)",
}


class IngestConfig(dg.Config):
    """Leave both empty for an incremental load; set them to backfill a date range."""
    start: str | None = None
    end: str | None = None


@dg.multi_asset(
    specs=[
        dg.AssetSpec(["bronze", table], description=desc, group_name="bronze",
                     kinds={"python", "parquet"})
        for table, desc in BRONZE_TABLES.items()
    ],
)
def bronze_layer(context: dg.AssetExecutionContext, config: IngestConfig):
    start = date.fromisoformat(config.start) if config.start else None
    end = date.fromisoformat(config.end) if config.end else None
    context.log.info("bronze load: %s", f"backfill {start} -> {end or start}" if start else "incremental")
    state = ingest.run(start=start, end=end or start)
    for table in BRONZE_TABLES:
        s = state.get(table, {})
        yield dg.MaterializeResult(
            asset_key=["bronze", table],
            metadata={
                "loaded_through": s.get("loaded_through"),
                "rows_inserted": s.get("last_run_inserted", 0),
                "rows_revised": s.get("last_run_updated", 0),
            },
        )


@dbt_assets(manifest=dbt_project.manifest_path, project=dbt_project)
def dbt_models(context: dg.AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()


daily_refresh = dg.define_asset_job(
    "daily_refresh",
    selection=dg.AssetSelection.all(),
    description="Incremental bronze load, then dbt build (models + tests).",
)

defs = dg.Definitions(
    assets=[bronze_layer, dbt_models],
    jobs=[daily_refresh],
    schedules=[
        dg.ScheduleDefinition(job=daily_refresh, cron_schedule="23 11 * * *",
                              execution_timezone="UTC", name="daily_refresh_schedule"),
    ],
    resources={"dbt": DbtCliResource(project_dir=dbt_project)},
)
