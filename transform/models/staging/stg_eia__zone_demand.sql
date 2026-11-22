-- One row per ERCOT weather zone per UTC hour.
-- EIA occasionally publishes zero, negative or wildly spiked readings; those are
-- kept for auditing but `demand_mwh` is set to NULL so they can't skew averages.

with source as (
    select * from {{ source('bronze', 'eia_zone_demand') }}
),

with_neighbors as (
    select
        period                                              as period_utc,
        subba                                               as zone_code,
        value                                               as reported_mwh,
        median(value) over (
            partition by subba order by period
            rows between 12 preceding and 12 following
        )                                                   as rolling_median_mwh,
        _ingested_at                                        as ingested_at
    from source
)

select
    period_utc,
    zone_code,
    reported_mwh,
    case
        when reported_mwh is null or reported_mwh <= 0               then 'missing_or_non_positive'
        when reported_mwh > 2.5 * rolling_median_mwh                 then 'spike'
        when reported_mwh < 0.4 * rolling_median_mwh                 then 'dip'
        else 'ok'
    end                                                     as quality_flag,
    case
        when reported_mwh > 0
         and reported_mwh between 0.4 * rolling_median_mwh and 2.5 * rolling_median_mwh
        then reported_mwh
    end                                                     as demand_mwh,
    ingested_at
from with_neighbors
