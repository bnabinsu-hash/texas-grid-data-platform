-- How each zone's demand responds to temperature: average demand in 5°F bands,
-- indexed to that zone's demand at a mild 60-70°F (= 100).

with buckets as (
    select
        zone_code,
        temp_bucket_f,
        count(*)                        as hours,
        avg(demand_mwh)                 as avg_demand_mwh
    from {{ ref('fct_zone_hourly') }}
    where demand_mwh is not null and temp_bucket_f is not null
    group by zone_code, temp_bucket_f
),

baseline as (
    select zone_code, avg(demand_mwh) as mild_demand_mwh
    from {{ ref('fct_zone_hourly') }}
    where temp_f >= 60 and temp_f < 70 and demand_mwh is not null
    group by zone_code
)

select
    b.zone_code,
    z.zone_name,
    z.city,
    b.temp_bucket_f,
    b.hours,
    b.avg_demand_mwh,
    100 * b.avg_demand_mwh / bl.mild_demand_mwh     as demand_index_vs_mild
from buckets b
join baseline bl using (zone_code)
join {{ ref('dim_zone') }} z using (zone_code)
where b.hours >= 24     -- ignore bands with too few hours to be meaningful
