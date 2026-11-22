-- One row per local (Central time) calendar day covered by the data.

with bounds as (
    select min(local_date) as first_day, max(local_date) as last_day
    from {{ ref('int_zone_hourly_weather') }}
),

days as (
    select unnest(generate_series(first_day, last_day, interval 1 day))::date as date_day
    from bounds
)

select
    date_day,
    extract(year from date_day)::int                         as year,
    extract(month from date_day)::int                        as month,
    strftime(date_day, '%b')                                 as month_name,
    extract(quarter from date_day)::int                      as quarter,
    extract(isodow from date_day)::int                       as day_of_week,      -- 1 = Monday
    strftime(date_day, '%a')                                 as day_name,
    extract(isodow from date_day) >= 6                       as is_weekend,
    case
        when extract(month from date_day) in (12, 1, 2) then 'Winter'
        when extract(month from date_day) in (3, 4, 5)  then 'Spring'
        when extract(month from date_day) in (6, 7, 8)  then 'Summer'
        else 'Fall'
    end                                                      as season
from days
