{{
    config(
        materialized='incremental',
        unique_key=['zone_code', 'period_utc'],
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}

-- Grain: one ERCOT weather zone, one hour. Incremental: each run only
-- reprocesses the most recent few days (EIA revises recent hours).

select
    zone_code,
    period_utc,
    period_local,
    local_date,
    local_hour,
    demand_mwh,
    reported_mwh,
    quality_flag,
    temp_f,
    feels_like_f,
    humidity_pct,
    wind_mph,
    cloud_cover_pct,
    solar_radiation_wm2,
    cooling_degree_hours,
    heating_degree_hours,
    temp_bucket_f
from {{ ref('int_zone_hourly_weather') }}
{{ incremental_window('period_utc') }}
