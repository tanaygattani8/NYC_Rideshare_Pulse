{#
  Grain: month x provider x measure x bucket. Full history.
  Sums and averages can't be turned back into a distribution, so gold keeps bucket counts:
    fare: $5 buckets of base_passenger_fare, valid fares only; bucket 100 means "$100 and up"
    wait: 1-minute buckets of request->pickup wait, using agg_hourly_demand's 0-60 min rule
          (so counts reconcile with its wait_trips); bucket 30 means "30 minutes and up"
#}
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='month_start',
    on_schema_change='fail'
) }}

with trips as (
    select * from {{ ref('stg_trips') }}
    {{ month_filter('pickup_date') }}
)

select
    cast(date_trunc('month', pickup_date) as date)                                as month_start,
    provider,
    'fare'                                                        as measure,
    cast(least(floor(base_passenger_fare / 5) * 5, 100) as bigint) as bucket,
    count(*)                                                      as trips
from trips
where has_valid_fare
group by 1, 2, 3, 4

union all

select
    cast(date_trunc('month', pickup_date) as date),
    provider,
    'wait',
    least(wait_seconds // 60, 30),
    count(*)
from trips
where wait_seconds between 0 and 3600
group by 1, 2, 3, 4
