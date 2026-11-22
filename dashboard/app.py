"""
Texas grid dashboard - reads the gold layer of the DuckDB warehouse.

    streamlit run dashboard/app.py

If the warehouse doesn't exist yet (e.g. on Streamlit Cloud), it is built from
the committed bronze layer with `dbt build` on first load. No API key needed.
"""
import os
import subprocess
from datetime import timedelta
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("BRONZE_PATH", str(ROOT / "data" / "bronze"))
os.environ.setdefault("WAREHOUSE_PATH", str(ROOT / "data" / "warehouse" / "grid.duckdb"))
WAREHOUSE = Path(os.environ["WAREHOUSE_PATH"])

st.set_page_config(page_title="Texas Grid Data Platform", page_icon="⚡", layout="wide")


@st.cache_resource
def connect():
    if not WAREHOUSE.exists():
        WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
        with st.spinner("Building the warehouse from the bronze layer (first run only)..."):
            subprocess.run(["dbt", "build", "--quiet"], cwd=ROOT / "transform", check=True)
    return duckdb.connect(str(WAREHOUSE), read_only=True)


con = connect()


def q(sql: str, params=None) -> pd.DataFrame:
    return con.execute(sql, params or []).df()


first, last = con.execute("SELECT MIN(local_date), MAX(local_date) FROM gold.mart_daily_grid").fetchone()

st.title("⚡ Texas Power Grid")
st.caption(f"ERCOT hourly demand, generation and weather, {first:%b %Y} – {last:%b %d, %Y}. "
           "Data: U.S. Energy Information Administration + Open-Meteo. Updated daily by the pipeline.")

# ---------------------------------------------------------------- filters
default_start = max(first, last - timedelta(days=365))
start, end = st.date_input("Date range", (default_start, last), min_value=first, max_value=last)
params = [start, end]

# ---------------------------------------------------------------- KPIs
k = q("""
    SELECT MAX(peak_demand_mw) AS peak, ARG_MAX(local_date, peak_demand_mw) AS peak_day,
           AVG(forecast_mape) AS mape, SUM(total_demand_mwh) AS energy,
           SUM(renewable_share * total_demand_mwh) / SUM(total_demand_mwh) AS renewable
    FROM gold.mart_daily_grid WHERE local_date BETWEEN ? AND ?""", params).iloc[0]
record = con.execute("SELECT MAX(peak_demand_mw), ARG_MAX(local_date, peak_demand_mw) "
                     "FROM gold.mart_daily_grid").fetchone()
c = st.columns(4)
c[0].metric("Peak demand in range", f"{k.peak / 1000:,.1f} GW", help=f"on {k.peak_day:%b %d, %Y}")
c[1].metric("All-time peak in data", f"{record[0] / 1000:,.1f} GW", help=f"on {record[1]:%b %d, %Y}")
c[2].metric("Renewable share (wind + solar + hydro)", f"{k.renewable:.0%}")
c[3].metric("Day-ahead forecast error (MAPE)", f"{k.mape:.1%}")

# ---------------------------------------------------------------- demand
st.subheader("Daily peak demand")
daily = q("""SELECT local_date AS date, peak_demand_mw / 1000 AS peak_gw, max_temp_f
             FROM gold.mart_daily_grid WHERE local_date BETWEEN ? AND ? ORDER BY 1""", params)
st.line_chart(daily, x="date", y="peak_gw", color="#2a78d6", y_label="GW")

left, right = st.columns(2)
with left:
    st.subheader("Generation mix by month")
    mix = q("""
        SELECT month_start AS month,
               gas_share AS Gas, wind_share AS Wind, solar_share AS Solar,
               coal_share AS Coal, nuclear_share AS Nuclear,
               storage_share AS Storage, other_share AS Other
        FROM gold.mart_monthly_generation_mix
        WHERE month_start BETWEEN date_trunc('month', ?::DATE) AND ? ORDER BY 1""", params)
    st.area_chart(mix, x="month", y=["Gas", "Wind", "Solar", "Coal", "Nuclear", "Storage", "Other"],
                  stack="normalize")

with right:
    st.subheader("How demand responds to temperature")
    zones = q("SELECT zone_code, zone_name || ' (' || city || ')' AS label FROM gold.dim_zone ORDER BY 1")
    pick = st.multiselect("Zones", zones["label"], default=list(zones["label"][zones.zone_code.isin(["NCEN", "COAS", "FWES"])]))
    codes = zones.loc[zones["label"].isin(pick), "zone_code"].tolist() or ["NCEN"]
    resp = q("""SELECT temp_bucket_f AS temp_f, zone_name, demand_index_vs_mild
                FROM gold.mart_zone_temperature_response
                WHERE zone_code IN (SELECT UNNEST(?)) ORDER BY 1""", [codes])
    wide = resp.pivot(index="temp_f", columns="zone_name", values="demand_index_vs_mild")
    st.line_chart(wide, y_label="Demand index (60-70°F = 100)", x_label="Temperature (°F)")

st.subheader("Average day: demand by hour")
profile = q("""
    SELECT local_hour AS hour,
           AVG(CASE WHEN month(local_date) IN (6,7,8) THEN demand_mwh END) / 1000 AS "Summer",
           AVG(CASE WHEN month(local_date) IN (12,1,2) THEN demand_mwh END) / 1000 AS "Winter",
           AVG(solar_mwh) / 1000 AS "Solar output"
    FROM gold.fct_grid_hourly WHERE local_date BETWEEN ? AND ?
    GROUP BY 1 ORDER BY 1""", params)
st.line_chart(profile, x="hour", y=["Summer", "Winter", "Solar output"], y_label="GW")

st.subheader("Highest-demand days")
st.dataframe(q("""
    SELECT local_date AS date, ROUND(peak_demand_mw / 1000, 1) AS peak_gw,
           peak_hour_local AS peak_hour, ROUND(max_temp_f) AS max_temp_f, ROUND(min_temp_f) AS min_temp_f,
           ROUND(100 * wind_share, 1) AS wind_pct, ROUND(100 * solar_share, 1) AS solar_pct
    FROM gold.mart_daily_grid WHERE local_date BETWEEN ? AND ?
    ORDER BY peak_demand_mw DESC LIMIT 10""", params), hide_index=True, width="stretch")
