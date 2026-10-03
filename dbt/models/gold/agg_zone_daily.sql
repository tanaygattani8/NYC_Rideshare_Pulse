{#
  Grain: day x pickup zone x provider. Full history. Zone attributes are denormalized in
  so the dashboard never joins. Additive measures only (see agg_hourly_demand).
#}
{{ config(
    materialized='incremental',
    incremental_strategy='insert_overwrite',
    partition_by={'field': 'pickup_date', 'data_type': 'date', 'granularity': 'month', 'copy_partitions': true},
    cluster_by=['pickup_zone_id', 'provider'],
    on_schema_change='fail'
) }}

with trips as (
    select * from {{ ref('stg_trips') }}
    {{ month_filter('pickup_date') }}
),

zone_daily as (
    select
        pickup_date,
        pickup_zone_id,
        provider,
        count(*)                                                  as trips,
        countif(has_valid_fare)                                   as fare_trips,
        sum(if(has_valid_fare, base_passenger_fare, 0))           as gross_fare,
        sum(if(has_valid_fare, driver_pay, 0))                    as driver_pay,
        countif(wait_seconds between 0 and 3600)                  as wait_trips,
        sum(if(wait_seconds between 0 and 3600, wait_seconds, 0)) as wait_seconds,
        countif(dropoff_zone_id in (1, 132, 138))                 as airport_dropoffs  -- EWR, JFK, LGA
    from trips
    group by 1, 2, 3
)

select
    zd.pickup_date,
    zd.pickup_zone_id,
    z.zone_name,
    z.borough,
    z.service_zone,
    z.is_known_zone,
    zd.provider,
    zd.* except (pickup_date, pickup_zone_id, provider)
from zone_daily as zd
left join {{ ref('dim_zone') }} as z on z.zone_id = zd.pickup_zone_id
