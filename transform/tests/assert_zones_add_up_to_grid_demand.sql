-- The eight weather zones should add up to ERCOT's total demand. Flag hours
-- where they differ by more than 5% (warn only: EIA's series are published
-- separately and occasionally disagree).
{{ config(severity='warn') }}

select
    period_utc,
    demand_mwh,
    sum_zone_demand_mwh,
    abs(sum_zone_demand_mwh - demand_mwh) / demand_mwh as pct_difference
from {{ ref('fct_grid_hourly') }}
where demand_mwh > 0
  and sum_zone_demand_mwh is not null
  and abs(sum_zone_demand_mwh - demand_mwh) / demand_mwh > 0.05
