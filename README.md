# ⚡ Texas Power Grid Data Platform

A production-style **data engineering platform** for the Texas power grid (ERCOT). Every day it pulls new hourly electricity data from the U.S. Energy Information Administration (EIA) and weather from Open-Meteo, **loads only what's new**, models it with **dbt** into silver and gold layers, runs **39 data tests**, and is orchestrated by **Dagster**. Everything runs in **Docker** and on a daily **GitHub Actions** schedule.

**Stack:** Python · DuckDB · dbt · Dagster · Docker · GitHub Actions · Parquet · SQL · pytest · Streamlit

![daily-refresh](https://github.com/bnabinsu-hash/texas-grid-data-platform/actions/workflows/ingest.yml/badge.svg) ![ci](https://github.com/bnabinsu-hash/texas-grid-data-platform/actions/workflows/ci.yml/badge.svg)

**At a glance:** 1.86 million rows of hourly data since January 2019, covering 8 weather zones and 9 fuel types, refreshed every morning.

---

## Architecture

```mermaid
flowchart LR
    subgraph sources[Sources]
        E[EIA Open Data API<br/>zone demand, grid demand,<br/>forecast, fuel mix]
        W[Open-Meteo archive<br/>hourly weather, 8 cities]
    end
    subgraph dagster[Dagster job: daily_refresh]
        I[ingest/<br/>incremental load<br/>watermark + 3-day revision window]
        subgraph dbt[dbt on DuckDB]
            S[silver<br/>staging views:<br/>clean, flag anomalies]
            G[gold<br/>facts, dims, marts<br/>2 incremental models]
        end
    end
    E --> I
    W --> I
    I -->|upsert| B[(bronze<br/>Parquet, partitioned<br/>by year/month)]
    B --> S --> G
    G --> D[Streamlit dashboard]
    G --> C[Charts + analysis]
    T[39 dbt tests<br/>= Dagster asset checks] -.-> S
    T -.-> G
    GH[GitHub Actions<br/>daily 11:23 UTC] -->|runs| dagster
```

### What each layer does

| Layer | Where | How |
|---|---|---|
| **Bronze** | `data/bronze/<table>/year=YYYY/month=MM.parquet` | Raw API rows. **Upserts** keyed on (hour, zone/fuel/type): re-loading never creates duplicates, revised values replace old ones, and unchanged rows keep their original `_ingested_at`. |
| **Silver** | dbt `staging/`, `intermediate/` (views) | Typed and renamed. Zone readings that are zero, negative, or a spike or dip versus the surrounding 25 hours get flagged and nulled. Fuels are mapped to groups. UTC is converted to Central time. |
| **Gold** | dbt `marts/` (tables) | `fct_zone_hourly` and `fct_grid_hourly` are **incremental models**. Alongside them sit `dim_zone`, `dim_date`, and marts for daily peaks, temperature response and monthly generation mix. |

### Data engineering features

- **Incremental loading.** Each dataset keeps a watermark in `data/bronze/_state.json`. A daily run fetches only the hours since the watermark, plus a **3-day lookback**, because EIA revises recent hours.
- **Backfills.** You can reload any date range: `make backfill START=2021-02-01 END=2021-02-28`, the Dagster job with run config, or the **Run workflow** button in GitHub Actions with start and end dates.
- **Idempotent, partitioned storage.** Month-partitioned Parquet with upserts, so any run can be repeated safely.
- **Orchestration.** A Dagster asset graph links the bronze assets to the dbt models. **Every dbt test is a Dagster asset check**, there's a daily schedule, and the bronze step records metadata (rows inserted and revised, loaded-through time).
- **Data quality.** 39 dbt tests, 3 of them custom generic tests written for this project (`unique_combination`, `value_between`, `no_hour_gaps`), plus a reconciliation test checking that zones add up to the grid total. **Source freshness** checks warn if data goes stale.
- **CI/CD.** Every push runs unit tests, a full `dbt build` on the real data, a Dagster definitions check and a Docker image build. A separate workflow runs the pipeline daily and commits new data.
- **Secrets handling.** The EIA key lives in a GitHub secret or a local `.env` file, never in code, and HTTP errors are logged without the request URL so the key can't leak into logs.
- **Reproducible.** `docker compose up` starts Dagster and the dashboard.

---

## Findings

### 1. Texas demand is surging, with a new record of 91 GW
ERCOT's highest hourly demand went from **74.5 GW in 2019 to 85.5 GW in 2024**. In 2026 it hit **91.1 GW on July 22 at 6 pm**, and on 45 days in 2026 so far, demand topped every peak from earlier years. Average load from January to October is **up 33% since 2019** (44.8 → 59.7 GW), and annual energy grew **27%** from 2019 to 2025 (384 → 488 TWh).

![Annual peak demand](images/annual_peak_demand.png)

### 2. Solar went from 1% to 16% of Texas electricity
Between 2019 and 2026 (so far), **solar grew from 1.0% to 16.4%** of ERCOT generation. Coal fell from 20.4% to 12.1%, and natural gas from 47% to 41%. Wind held steady at about 23%. Carbon-free sources (wind, solar, nuclear and hydro) rose **from 32% to 47%**.

![Generation mix](images/generation_mix_by_year.png)

### 3. Solar moved the grid's hardest hour from 5 pm to 9 pm
Total demand still peaks around 5 pm in summer. But **"net load"** (demand left after wind and solar, which other plants must cover) now peaks at **9 pm**, after sunset. That shift happened in 2023. Batteries have started filling the gap: their output now peaks at 9 pm too, averaging up to 8.5 GW on 2026 summer evenings.

![Net load shift](images/summer_net_load_shift.png)

### 4. Winter Storm Uri: the grid fell 29 GW short
In February 2021, the day-ahead forecast (what Texans needed) and actual demand served tracked closely until **February 15**. Then demand served collapsed: on February 15–16 it averaged 45–50 GW, against a forecast of 67–70 GW. **At the worst hour, the grid delivered 29 GW less than forecast.** That gap is the rolling blackouts. Every major source fell at once: gas output dropped from 37 GW to 29 GW, coal from 11 GW to 7 GW, nuclear lost a unit (5.1 to 3.8 GW) and wind fell to 2.5 GW. The day-ahead forecast error hit **49% on February 16**, against about 2% on a normal day.

![Winter Storm Uri](images/winter_storm_uri.png)

### 5. Dallas reacts to both heat and cold; Midland barely reacts at all
At 105°F, Dallas-area demand is **2.4×** its demand on a mild day, and at 10°F it's **2.1×**. Many Dallas homes heat with electricity. Houston climbs to 2× in heat but only 1.3× in cold. **Far West Texas (Midland) stays almost flat** in any weather, most likely because its load is dominated by oil-field operations that run around the clock.

![Temperature response](images/temperature_response.png)

### 6. The day-ahead forecast is usually within 2–3%, except in extreme cold
The typical day-ahead forecast error is 2–3% (1.7% in 2026). Below 20°F it exceeds 20%, mostly because of Uri: demand that went unserved can't match the forecast.

---

## Data quality notes

The tests caught real issues in the source data, which are handled or documented:

| Issue | Found by | Handling |
|---|---|---|
| A new EIA fuel code `UES` (unknown energy storage) appeared in Nov 2024 | `relationships` test on fuel codes (warn) | Added to the `fuel_types` seed and mapped to Storage |
| 9 zone readings were spikes or dips versus their neighbors | rolling-median rule in staging | Flagged in `quality_flag`; `demand_mwh` set to NULL |
| 1,270 missing zone-hours (0.2%), including a **49-hour EIA outage on Dec 3–5, 2025** | `no_hour_gaps` test (warn) | Left as gaps, not filled in with made-up values. The incremental load picks them up if EIA backfills them. |
| Zone totals disagree with the ERCOT total by more than 5% in 411 hours, mostly in 2025 | `assert_zones_add_up_to_grid_demand` (warn) | Documented. The average gap is 0.1% for 2019–2023. |
| The weather archive lags real time by about 5 days | source freshness config | Weather loads up to today minus 6 days; the incremental load fills in the rest later |

---

## How to run

### Option 1: Docker (one command)
```bash
cp .env.example .env              # paste your free EIA API key
docker compose up --build
```
- Dagster UI → http://localhost:3000 (click **Materialize all**)
- Dashboard → http://localhost:8501

### Option 2: Local Python
```bash
pip install -r requirements.txt
make build        # dbt: build silver + gold from the committed bronze data, run all tests
make dashboard    # Streamlit dashboard
make dagster      # Dagster UI
make test         # unit tests
make charts       # rebuild README charts
make docs         # dbt docs site (lineage graph, column docs)

export EIA_API_KEY=...            # only needed to pull new data
make ingest                       # incremental load
make backfill START=2021-02-01 END=2021-02-28
```

The bronze layer is committed to the repo, so `make build` and the dashboard work **without an API key**.

### Deploy the dashboard (free)
Go to [share.streamlit.io](https://share.streamlit.io) → **New app** → pick this repo → main file `dashboard/app.py`. The app builds the warehouse from the bronze data on first load.

---

## Project structure

```
texas-grid-data-platform/
├── ingest/                      # extract + load (bronze)
│   ├── eia.py                   # EIA API v2 client (pagination, sorting, facets)
│   ├── weather.py               # Open-Meteo archive client (8 locations per call)
│   ├── bronze.py                # partitioned Parquet upserts + watermark state
│   ├── http.py                  # retries with backoff, never logs secrets
│   ├── config.py                # zones, datasets, history start, lookback window
│   └── run.py                   # CLI: incremental or --start/--end backfill
├── transform/                   # dbt project (silver + gold)
│   ├── models/staging/          # 4 staging views + source definitions + freshness
│   ├── models/intermediate/     # zone x weather join, fuel mix pivot
│   ├── models/marts/            # facts, dims, marts (2 incremental)
│   ├── seeds/                   # weather_zones, fuel_types reference data
│   ├── tests/generic/           # custom generic tests
│   └── macros/                  # schema naming, timezone, incremental window
├── orchestration/definitions.py # Dagster assets, job, schedule, dbt integration
├── dashboard/app.py             # Streamlit dashboard
├── analysis/make_charts.py      # README charts
├── tests/                       # 16 pytest tests (ingestion + orchestration)
├── data/bronze/                 # the bronze lake (committed, updated daily)
├── Dockerfile, docker-compose.yml
└── .github/workflows/
    ├── ingest.yml               # daily-refresh: Dagster job + commit new data
    └── ci.yml                   # tests, dbt build, Dagster check, Docker build, docs
```

## Data sources

- **[EIA Open Data API v2](https://www.eia.gov/opendata/)**: `electricity/rto` hourly data for ERCOT. This covers demand by weather zone (`region-sub-ba-data`), ERCOT-wide demand, day-ahead demand forecast, net generation and interchange (`region-data`), and generation by fuel type (`fuel-type-data`).
- **[Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)**: hourly temperature, feels-like temperature, humidity, precipitation, wind, cloud cover and solar radiation for one city per weather zone. That means Houston, Tyler, Midland, Dallas, Wichita Falls, Austin, Corpus Christi and Abilene.

Each zone's weather comes from one representative city, so it's an approximation of conditions across the whole zone.

## Next steps
- Move the bronze layer to cloud object storage (S3/GCS) and the warehouse to MotherDuck or BigQuery
- Partition the Dagster bronze assets by day for UI-driven backfills
- Add a demand-forecasting model and compare it with ERCOT's day-ahead forecast
- Add real-time ERCOT price data to study price spikes during heat waves
