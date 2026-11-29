{#
  Grain: month x provider x from_area x to_area. Full history, ~9k rows.
  Where trips go between boroughs and airports. Area-level, not zone-to-zone: a zone x zone
  table would be millions of rows for detail no chart shows.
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
    cast(date_trunc('month', t.pickup_date) as date)                      as month_start,
    t.provider,
    pickup_zone.area                                      as from_area,
    dropoff_zone.area                                     as to_area,
    count(*)                                              as trips,
    count_if(t.has_valid_fare)                             as fare_trips,
    sum(if(t.has_valid_fare, t.base_passenger_fare, 0))   as gross_fare
from trips as t
left join {{ ref('dim_zone') }} as pickup_zone  on pickup_zone.zone_id  = t.pickup_zone_id
left join {{ ref('dim_zone') }} as dropoff_zone on dropoff_zone.zone_id = t.dropoff_zone_id
group by 1, 2, 3, 4
