-- Zone demand joined to that zone's weather in the same hour, plus local-time
-- calendar fields and heating / cooling degree-hours (base 65°F).

with demand as (
    select * from {{ ref('stg_eia__zone_demand') }}
),

weather as (
    select * from {{ ref('stg_openmeteo__weather') }}
),

joined as (
    select
        d.period_utc,
        {{ to_local('d.period_utc') }}                      as period_local,
        d.zone_code,
        d.demand_mwh,
        d.reported_mwh,
        d.quality_flag,
        w.temp_f,
        w.feels_like_f,
        w.humidity_pct,
        w.wind_mph,
        w.cloud_cover_pct,
        w.solar_radiation_wm2
    from demand d
    left join weather w
        on w.zone_code = d.zone_code
       and w.period_utc = d.period_utc
)

select
    *,
    cast(period_local as date)                              as local_date,
    extract(hour from period_local)::int                    as local_hour,
    greatest(temp_f - 65, 0)                                as cooling_degree_hours,
    greatest(65 - temp_f, 0)                                as heating_degree_hours,
    floor(temp_f / 5) * 5                                   as temp_bucket_f
from joined
