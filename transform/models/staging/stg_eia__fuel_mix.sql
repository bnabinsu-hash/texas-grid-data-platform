-- Hourly ERCOT generation by fuel, labelled with the fuel_types reference seed.

with source as (
    select * from {{ source('bronze', 'eia_fuel_mix') }}
),

fuels as (
    select * from {{ ref('fuel_types') }}
)

select
    s.period                                                as period_utc,
    s.fueltype                                              as fuel_code,
    coalesce(f.fuel_name, s.type_name)                      as fuel_name,
    coalesce(f.fuel_group, 'Other')                         as fuel_group,
    coalesce(f.is_renewable, false)                         as is_renewable,
    coalesce(f.is_carbon_free, false)                       as is_carbon_free,
    s.value                                                 as generation_mwh,
    s._ingested_at                                          as ingested_at
from source s
left join fuels f on f.fuel_code = s.fueltype
