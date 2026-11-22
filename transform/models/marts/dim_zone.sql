select
    zone_code,
    zone_name,
    city,
    region_type,
    latitude,
    longitude
from {{ ref('weather_zones') }}
