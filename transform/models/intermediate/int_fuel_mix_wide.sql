-- One row per hour with generation by fuel group as columns.

with fuel as (
    select * from {{ ref('stg_eia__fuel_mix') }}
)

select
    period_utc,
    sum(case when fuel_group = 'Gas'     then generation_mwh else 0 end)        as gas_mwh,
    sum(case when fuel_group = 'Coal'    then generation_mwh else 0 end)        as coal_mwh,
    sum(case when fuel_group = 'Nuclear' then generation_mwh else 0 end)        as nuclear_mwh,
    sum(case when fuel_group = 'Wind'    then generation_mwh else 0 end)        as wind_mwh,
    sum(case when fuel_group = 'Solar'   then generation_mwh else 0 end)        as solar_mwh,
    sum(case when fuel_group = 'Hydro'   then generation_mwh else 0 end)        as hydro_mwh,
    sum(case when fuel_group = 'Storage' then generation_mwh else 0 end)        as storage_mwh,
    sum(case when fuel_group not in ('Gas', 'Coal', 'Nuclear', 'Wind', 'Solar', 'Hydro', 'Storage')
             then generation_mwh else 0 end)                                    as other_mwh,
    sum(generation_mwh)                                                          as total_generation_mwh,
    sum(case when is_renewable then generation_mwh else 0 end)                  as renewable_mwh,
    sum(case when is_carbon_free then generation_mwh else 0 end)                as carbon_free_mwh
from fuel
group by period_utc
