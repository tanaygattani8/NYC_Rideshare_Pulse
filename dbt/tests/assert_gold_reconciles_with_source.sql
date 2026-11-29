-- For every month present in bronze (the month being processed), both gold tables must hold
-- exactly the same number of trips and the same total fare as stg_trips, which they were
-- built from. Bronze is empty between runs, so at rest this compares nothing.
-- Trips dated outside the file's own month would show up here as a mismatch, on purpose:
-- they would otherwise be silently filtered out of gold. Returns mismatches (fails).
with source as (
    select
        cast(date_trunc('month', pickup_date) as date)                  as month,
        count(*)                                        as trips,
        sum(if(has_valid_fare, base_passenger_fare, 0)) as gross_fare
    from {{ ref('stg_trips') }}
    {{ month_filter('pickup_date') }}  -- the run's month only: strays are reported by build.py
    group by 1
),

gold as (
    select 'agg_hourly_demand' as model, cast(date_trunc('month', pickup_date) as date) as month,
           sum(trips) as trips, sum(gross_fare) as gross_fare
    from {{ ref('agg_hourly_demand') }} group by 1, 2
    union all
    select 'agg_zone_daily', cast(date_trunc('month', pickup_date) as date), sum(pickups), sum(gross_fare)
    from {{ ref('agg_zone_daily') }} group by 1, 2
)

select source.month, models.model, source.trips as source_trips, gold.trips as gold_trips,
       source.gross_fare as source_fare, gold.gross_fare as gold_fare
from source
cross join (select 'agg_hourly_demand' as model union all select 'agg_zone_daily') as models
left join gold on gold.month = source.month and gold.model = models.model
where gold.trips is null
   or gold.trips != source.trips
   or abs(gold.gross_fare - source.gross_fare) > 1  -- float sums differ by summation order; allow $1
