-- One row per local day: peak demand and when it hit, energy used,
-- temperature range, generation mix and how good the day-ahead forecast was.

with hourly as (
    select * from {{ ref('fct_grid_hourly') }}
),

ranked as (
    select
        *,
        row_number() over (partition by local_date order by demand_mwh desc nulls last) as demand_rank
    from hourly
)

select
    local_date,
    max(demand_mwh)                                                 as peak_demand_mw,
    max(case when demand_rank = 1 then local_hour end)              as peak_hour_local,
    sum(demand_mwh)                                                 as total_demand_mwh,
    count(*)                                                        as hours_reported,
    min(weighted_temp_f)                                            as min_temp_f,
    max(weighted_temp_f)                                            as max_temp_f,
    avg(forecast_abs_pct_error)                                     as forecast_mape,
    sum(wind_mwh) / nullif(sum(total_generation_mwh), 0)            as wind_share,
    sum(solar_mwh) / nullif(sum(total_generation_mwh), 0)           as solar_share,
    sum(gas_mwh) / nullif(sum(total_generation_mwh), 0)             as gas_share,
    sum(renewable_mwh) / nullif(sum(total_generation_mwh), 0)       as renewable_share
from ranked
group by local_date
