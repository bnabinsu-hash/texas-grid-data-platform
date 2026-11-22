{{
    config(
        materialized='incremental',
        unique_key='period_utc',
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}

-- Grain: one hour for the whole ERCOT grid - demand, the day-ahead forecast,
-- generation by fuel, and a demand-weighted statewide temperature.

with grid as (
    select * from {{ ref('stg_eia__grid_hourly') }}
    {{ incremental_window('period_utc') }}
),

fuel as (
    select * from {{ ref('int_fuel_mix_wide') }}
),

statewide_weather as (
    -- weight each zone's temperature by its demand, so Houston and Dallas count
    -- more than the sparsely populated west
    select
        period_utc,
        sum(temp_f * demand_mwh) / nullif(sum(case when temp_f is not null then demand_mwh end), 0)
                                                                    as weighted_temp_f,
        min(temp_f)                                                 as min_zone_temp_f,
        max(temp_f)                                                 as max_zone_temp_f,
        sum(demand_mwh)                                             as sum_zone_demand_mwh
    from {{ ref('int_zone_hourly_weather') }}
    group by period_utc
)

select
    g.period_utc,
    {{ to_local('g.period_utc') }}                                  as period_local,
    cast({{ to_local('g.period_utc') }} as date)                    as local_date,
    extract(hour from {{ to_local('g.period_utc') }})::int          as local_hour,
    g.demand_mwh,
    g.demand_forecast_mwh,
    g.demand_forecast_mwh - g.demand_mwh                            as forecast_error_mwh,
    abs(g.demand_forecast_mwh - g.demand_mwh) / nullif(g.demand_mwh, 0)
                                                                    as forecast_abs_pct_error,
    g.net_generation_mwh,
    g.interchange_mwh,
    f.gas_mwh,
    f.coal_mwh,
    f.nuclear_mwh,
    f.wind_mwh,
    f.solar_mwh,
    f.hydro_mwh,
    f.storage_mwh,
    f.other_mwh,
    f.total_generation_mwh,
    f.renewable_mwh,
    f.carbon_free_mwh,
    f.renewable_mwh / nullif(f.total_generation_mwh, 0)             as renewable_share,
    f.carbon_free_mwh / nullif(f.total_generation_mwh, 0)           as carbon_free_share,
    w.weighted_temp_f,
    w.min_zone_temp_f,
    w.max_zone_temp_f,
    w.sum_zone_demand_mwh
from grid g
left join fuel f using (period_utc)
left join statewide_weather w using (period_utc)
