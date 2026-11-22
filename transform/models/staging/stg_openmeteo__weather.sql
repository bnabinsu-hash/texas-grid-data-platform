-- Hourly weather per ERCOT weather zone (US units).

select
    period                                                  as period_utc,
    zone                                                    as zone_code,
    temperature_2m                                          as temp_f,
    apparent_temperature                                    as feels_like_f,
    relative_humidity_2m                                    as humidity_pct,
    precipitation                                           as precip_in,
    wind_speed_10m                                          as wind_mph,
    cloud_cover                                             as cloud_cover_pct,
    shortwave_radiation                                     as solar_radiation_wm2,
    _ingested_at                                            as ingested_at
from {{ source('bronze', 'weather_hourly') }}
