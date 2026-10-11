{#
  Grain: day x zone x provider. Full history. Where trips start (pickups) and end (dropoffs),
  with zone attributes denormalized so the dashboard never joins. Additive measures only.
  Fare and wait measures belong to the pickup side.
  Dropoffs are filed under the trip's PICKUP date: a trip ending after midnight on a month's
  last day must stay in that month's partition, or monthly totals would not reconcile.
#}
{{ config(
    materialized='incremental',
    incremental_strategy='insert_overwrite',
    partition_by={'field': 'pickup_date', 'data_type': 'date', 'granularity': 'month', 'copy_partitions': true},
    cluster_by=['zone_id', 'provider'],
    on_schema_change='fail'
) }}

with trips as (
    select * from {{ ref('stg_trips') }}
    {{ month_filter('pickup_date') }}
),

pickups as (
    select
        pickup_date,
        pickup_zone_id                                            as zone_id,
        provider,
        count(*)                                                  as pickups,
        countif(has_valid_fare)                                   as fare_trips,
        sum(if(has_valid_fare, base_passenger_fare, 0))           as gross_fare,
        sum(if(has_valid_fare, driver_pay, 0))                    as driver_pay,
        countif(wait_seconds between 0 and 3600)                  as wait_trips,
        sum(if(wait_seconds between 0 and 3600, wait_seconds, 0)) as wait_seconds
    from trips
    group by 1, 2, 3
),

dropoffs as (
    select pickup_date, dropoff_zone_id as zone_id, provider, count(*) as dropoffs
    from trips
    group by 1, 2, 3
),

-- A zone can have dropoffs but no pickups that day (or the reverse), hence the full join.
zone_daily as (
    select
        pickup_date,
        zone_id,
        provider,
        coalesce(p.pickups, 0)      as pickups,
        coalesce(d.dropoffs, 0)     as dropoffs,
        coalesce(p.fare_trips, 0)   as fare_trips,
        coalesce(p.gross_fare, 0)   as gross_fare,
        coalesce(p.driver_pay, 0)   as driver_pay,
        coalesce(p.wait_trips, 0)   as wait_trips,
        coalesce(p.wait_seconds, 0) as wait_seconds
    from pickups as p
    full outer join dropoffs as d using (pickup_date, zone_id, provider)
)

select
    zd.pickup_date,
    zd.zone_id,
    z.zone_name,
    z.borough,
    z.area,
    z.service_zone,
    z.is_known_zone,
    zd.provider,
    zd.* except (pickup_date, zone_id, provider)
from zone_daily as zd
left join {{ ref('dim_zone') }} as z on z.zone_id = zd.zone_id
