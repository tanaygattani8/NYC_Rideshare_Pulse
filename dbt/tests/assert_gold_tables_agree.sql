-- All four gold tables are built from the same trips, so per month x provider their counts
-- must agree exactly. A mismatch means one model's filter drifted (e.g. a different "valid
-- wait" rule), which would make two charts on the same page disagree. Gold is small, so this
-- checks all of history on every run. Returns disagreements (fails) if any.
with keys as (
    select month_start, provider from {{ ref('agg_hourly_demand') }}
    union distinct
    select month_start, provider from {{ ref('agg_trip_distributions') }}
    union distinct
    select cast(date_trunc('month', pickup_date) as date), provider from {{ ref('agg_zone_daily') }}
    union distinct
    select month_start, provider from {{ ref('agg_borough_flows') }}
),

hourly as (
    select month_start, provider,
           sum(trips) as trips, sum(fare_trips) as fare_trips, sum(wait_trips) as wait_trips
    from {{ ref('agg_hourly_demand') }} group by 1, 2
),

dist as (
    select month_start, provider,
           sum(if(measure = 'fare', trips, 0)) as fare_trips,
           sum(if(measure = 'wait', trips, 0)) as wait_trips
    from {{ ref('agg_trip_distributions') }} group by 1, 2
),

zones as (
    select cast(date_trunc('month', pickup_date) as date) as month_start, provider,
           sum(pickups) as pickups, sum(dropoffs) as dropoffs
    from {{ ref('agg_zone_daily') }} group by 1, 2
),

flows as (
    select month_start, provider, sum(trips) as trips
    from {{ ref('agg_borough_flows') }} group by 1, 2
)

select k.month_start, k.provider,
       h.trips, z.pickups, z.dropoffs, f.trips as flow_trips,
       h.fare_trips, d.fare_trips as dist_fare_trips,
       h.wait_trips, d.wait_trips as dist_wait_trips
from keys as k
left join hourly as h using (month_start, provider)
left join dist   as d using (month_start, provider)
left join zones  as z using (month_start, provider)
left join flows  as f using (month_start, provider)
where h.trips      is distinct from z.pickups
   or h.trips      is distinct from z.dropoffs
   or h.trips      is distinct from f.trips
   or h.fare_trips is distinct from d.fare_trips
   or h.wait_trips is distinct from d.wait_trips
