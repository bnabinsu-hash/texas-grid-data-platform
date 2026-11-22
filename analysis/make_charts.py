"""
Build the README charts from the gold layer.

    python -m analysis.make_charts      (or: make charts)
"""
import os
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "images"
WAREHOUSE = os.environ.get("WAREHOUSE_PATH", str(ROOT / "data" / "warehouse" / "grid.duckdb"))

# categorical slots in fixed order, plus text/surface tokens
S1, S2, S3, S4, S5, S6 = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"
NEUTRAL = "#a3a29c"
INK, INK_2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK_2,
    "axes.titlecolor": INK, "axes.titlesize": 13, "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False,
    "xtick.color": INK_2, "ytick.color": INK_2, "font.size": 10,
    "grid.color": GRID, "legend.frameon": False,
})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(IMAGES / name, dpi=150)
    plt.close(fig)
    print(f"saved images/{name}")


def annual_peak(con):
    df = con.sql("""
        SELECT year(local_date) AS yr, MAX(peak_demand_mw) / 1000 AS peak_gw,
               COUNT(*) AS n_days
        FROM gold.mart_daily_grid WHERE local_date >= '2019-01-01'
        GROUP BY 1 ORDER BY 1
    """).df()
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    colors = [S1 if y == df["yr"].max() else NEUTRAL for y in df["yr"]]
    ax.bar(df["yr"].astype(str), df["peak_gw"], color=colors, width=0.6)
    for i, (g, n) in enumerate(zip(df["peak_gw"], df["n_days"])):
        ax.text(i, g + 1, f"{g:.1f}", ha="center", color=INK, fontsize=9)
    ax.set_title("ERCOT's highest hourly demand each year (GW)")
    ax.set_ylabel("Peak demand (GW)")
    ax.set_ylim(0, df["peak_gw"].max() * 1.15)
    last = df.iloc[-1]
    if last["n_days"] < 365:
        ax.text(len(df) - 1, 4, "so far", ha="center", color=SURFACE, fontsize=8.5)
    ax.grid(axis="y"); ax.set_axisbelow(True)
    save(fig, "annual_peak_demand.png")


def generation_mix(con):
    df = con.sql("""
        SELECT year(local_date) AS yr,
               SUM(gas_mwh) AS "Natural gas", SUM(wind_mwh) AS "Wind", SUM(solar_mwh) AS "Solar",
               SUM(coal_mwh) AS "Coal", SUM(nuclear_mwh) AS "Nuclear",
               SUM(hydro_mwh + other_mwh + GREATEST(storage_mwh, 0)) AS "Other",
               SUM(total_generation_mwh) AS total
        FROM gold.fct_grid_hourly WHERE local_date >= '2019-01-01'
        GROUP BY 1 ORDER BY 1
    """).df()
    fuels = ["Natural gas", "Wind", "Solar", "Coal", "Nuclear", "Other"]
    colors = [S1, S2, S3, S4, S5, S6]
    shares = df[fuels].div(df[fuels].sum(axis=1), axis=0) * 100
    x = np.arange(len(df))
    fig, ax = plt.subplots(figsize=(9.5, 5))
    bottom = np.zeros(len(df))
    for fuel, color in zip(fuels, colors):
        ax.bar(x, shares[fuel], bottom=bottom, color=color, width=0.68, label=fuel,
               edgecolor=SURFACE, linewidth=1.5)
        for i in (0, len(df) - 1):           # direct labels on first and last year
            v = shares[fuel].iloc[i]
            if v >= 4:
                ax.text(i, bottom[i] + v / 2, f"{v:.0f}%", ha="center", va="center",
                        color=SURFACE if fuel != "Solar" else INK, fontsize=8.5, fontweight="bold")
        bottom += shares[fuel].values
    ax.set_xticks(x, df["yr"].astype(str))
    ax.set_ylim(0, 100)
    ax.set_ylabel("Share of ERCOT generation (%)")
    ax.set_title("Where Texas gets its electricity: solar's rise, coal's decline")
    ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0))
    save(fig, "generation_mix_by_year.png")


def winter_storm_uri(con):
    df = con.sql("""
        SELECT period_local, demand_mwh / 1000 AS actual, demand_forecast_mwh / 1000 AS forecast
        FROM gold.fct_grid_hourly
        WHERE local_date BETWEEN '2021-02-10' AND '2021-02-20'
        ORDER BY 1
    """).df()
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.plot(df["period_local"], df["forecast"], color=NEUTRAL, linewidth=2, label="Day-ahead forecast (demand Texans needed)")
    ax.plot(df["period_local"], df["actual"], color=S2, linewidth=2, label="Actual demand served")
    ax.fill_between(df["period_local"], df["actual"], df["forecast"],
                    where=df["forecast"] > df["actual"], color=S2, alpha=0.15, linewidth=0)
    gap = (df["forecast"] - df["actual"])
    i = int(gap.idxmax())
    ax.annotate(f"{gap.max():.0f} GW short\n(rolling blackouts)",
                (df["period_local"][i], (df["actual"][i] + df["forecast"][i]) / 2),
                xytext=(40, 0), textcoords="offset points", color=INK, fontsize=9.5,
                arrowprops=dict(arrowstyle="-", color=INK_2))
    ax.set_title("Winter Storm Uri, Feb 2021: the gap between demand and what the grid delivered")
    ax.set_ylabel("Hourly demand (GW)")
    ax.set_ylim(0, df[["actual", "forecast"]].max().max() * 1.15)
    ax.legend(loc="lower left")
    ax.grid(axis="y"); ax.set_axisbelow(True)
    fig.autofmt_xdate()
    save(fig, "winter_storm_uri.png")


def summer_net_load(con):
    df = con.sql("""
        SELECT year(local_date) AS yr, local_hour,
               AVG(demand_mwh - wind_mwh - solar_mwh) / 1000 AS net_gw
        FROM gold.fct_grid_hourly
        WHERE month(local_date) IN (7, 8) AND year(local_date) IN (2019, (SELECT MAX(year(local_date)) FROM gold.fct_grid_hourly WHERE month(local_date) = 8))
        GROUP BY 1, 2 ORDER BY 1, 2
    """).df()
    years = sorted(df["yr"].unique())
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for yr, color in zip(years, [NEUTRAL, S1]):
        d = df[df["yr"] == yr]
        ax.plot(d["local_hour"], d["net_gw"], color=color, linewidth=2, marker="o", markersize=4, label=str(yr))
        peak = d.loc[d["net_gw"].idxmax()]
        ax.annotate(f"{yr} peak: {int(peak.local_hour)}:00", (peak.local_hour, peak.net_gw),
                    xytext=(0, 9), textcoords="offset points", ha="center", color=INK, fontsize=9)
    ax.set_title("Summer 'net load' (demand minus wind and solar), average day")
    ax.set_xlabel("Hour of day (Central time)")
    ax.set_ylabel("Net load (GW)")
    ax.set_xticks(range(0, 24, 3), [f"{h}:00" for h in range(0, 24, 3)])
    ax.set_ylim(0, df["net_gw"].max() * 1.15)
    ax.legend(loc="lower right")
    ax.grid(axis="y"); ax.set_axisbelow(True)
    save(fig, "summer_net_load_shift.png")


def temperature_response(con):
    df = con.sql("""
        SELECT zone_code, city, temp_bucket_f + 2.5 AS temp_f, demand_index_vs_mild
        FROM gold.mart_zone_temperature_response
        WHERE zone_code IN ('NCEN', 'COAS', 'FWES')
        ORDER BY zone_code, temp_bucket_f
    """).df()
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for (zone, label), color in zip([("NCEN", "Dallas (North Central)"), ("COAS", "Houston (Coast)"),
                                     ("FWES", "Midland (Far West)")], [S1, S2, S3]):
        d = df[df["zone_code"] == zone]
        ax.plot(d["temp_f"], d["demand_index_vs_mild"], color=color, linewidth=2, marker="o", markersize=4, label=label)
        ax.text(d["temp_f"].iloc[-1] + 1.5, d["demand_index_vs_mild"].iloc[-1], label.split(" (")[0],
                color=INK, fontsize=9, va="center")
    ax.axhline(100, color=INK_2, linewidth=0.8, linestyle=(0, (3, 3)))
    ax.set_title("How demand rises with heat and cold (100 = demand at a mild 60-70°F)")
    ax.set_xlabel("Hourly temperature (°F)")
    ax.set_ylabel("Demand index")
    ax.set_xlim(df["temp_f"].min() - 3, df["temp_f"].max() + 14)
    ax.legend(loc="upper center")
    ax.grid(axis="y"); ax.set_axisbelow(True)
    save(fig, "temperature_response.png")


def main():
    IMAGES.mkdir(exist_ok=True)
    con = duckdb.connect(WAREHOUSE, read_only=True)
    try:
        annual_peak(con)
        generation_mix(con)
        winter_storm_uri(con)
        summer_net_load(con)
        temperature_response(con)
    finally:
        con.close()


if __name__ == "__main__":
    main()
