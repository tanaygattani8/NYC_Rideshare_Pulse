{#
  Grain: NYC wall-clock hour x provider. Full history (gold outlives silver's rolling window).
  Additive measures only (counts and sums): ratios like take rate or average wait are
  computed from these sums at query time, never by averaging stored ratios.
  Daily metrics, take rate and the demand profile are views on top of this table.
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
),

hourly as (
    select
        date_trunc('hour', picked_up_at)                       as pickup_hour,
        provider,
        count(*)                                               as trips,
        -- Fare measures share one row set (has_valid_fare) so take rate's numerator
        -- and denominator always describe the same trips.
        count_if(has_valid_fare)                                as fare_trips,
        sum(if(has_valid_fare, base_passenger_fare, 0))        as gross_fare,
        sum(if(has_valid_fare, driver_pay, 0))                 as driver_pay,
        sum(if(has_valid_fare, tips, 0))                       as tips,
        count_if(has_valid_distance)                            as distance_trips,
        sum(if(has_valid_distance, trip_miles, 0))             as trip_miles,
        -- ~1.2% of trips have pickup before request (likely scheduled rides); waits over
        -- an hour are outliers. Both stay in `trips` but are left out of wait measures.
        count_if(wait_seconds between 0 and 3600)               as wait_trips,
        sum(if(wait_seconds between 0 and 3600, wait_seconds, 0)) as wait_seconds,
        count_if(is_shared_match)                               as shared_trips,
        sum(congestion_surcharge)                              as congestion_surcharges,
        sum(cbd_congestion_fee)                                as cbd_congestion_fees
    from trips
    group by 1, 2
)

select
    cast(h.pickup_hour as date)         as pickup_date,
    h.pickup_hour,
    extract(hour from h.pickup_hour)    as hour_of_day,
    d.month_start,
    d.day_of_week,
    d.day_name,
    d.is_weekend,
    d.is_holiday,
    h.provider,
    w.temperature_c,
    w.precipitation_mm,
    w.snowfall_cm,
    w.weather_condition,
    w.is_precipitating,
    w.is_snowing,
    h.* exclude (pickup_hour, provider)
from hourly as h
left join {{ ref('dim_date') }}    as d on d.date_day = cast(h.pickup_hour as date)
left join {{ ref('dim_weather') }} as w on w.weather_hour = h.pickup_hour
