-- ERCOT-wide hourly series, pivoted from long (one row per type) to wide.

with source as (
    select * from {{ source('bronze', 'eia_grid_hourly') }}
)

select
    period                                                  as period_utc,
    max(case when type = 'D'  then value end)               as demand_mwh,
    max(case when type = 'DF' then value end)               as demand_forecast_mwh,
    max(case when type = 'NG' then value end)               as net_generation_mwh,
    max(case when type = 'TI' then value end)               as interchange_mwh,
    max(_ingested_at)                                       as ingested_at
from source
group by period
