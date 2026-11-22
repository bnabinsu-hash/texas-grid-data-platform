-- Monthly ERCOT generation by fuel group (share of total), for trend analysis.

select
    date_trunc('month', local_date)::date                           as month_start,
    sum(total_generation_mwh)                                       as total_generation_mwh,
    sum(gas_mwh)     / nullif(sum(total_generation_mwh), 0)         as gas_share,
    sum(coal_mwh)    / nullif(sum(total_generation_mwh), 0)         as coal_share,
    sum(nuclear_mwh) / nullif(sum(total_generation_mwh), 0)         as nuclear_share,
    sum(wind_mwh)    / nullif(sum(total_generation_mwh), 0)         as wind_share,
    sum(solar_mwh)   / nullif(sum(total_generation_mwh), 0)         as solar_share,
    sum(storage_mwh) / nullif(sum(total_generation_mwh), 0)         as storage_share,
    sum(hydro_mwh + other_mwh) / nullif(sum(total_generation_mwh), 0) as other_share,
    max(demand_mwh)                                                 as peak_demand_mw,
    avg(forecast_abs_pct_error)                                     as forecast_mape
from {{ ref('fct_grid_hourly') }}
where total_generation_mwh > 0
group by 1
