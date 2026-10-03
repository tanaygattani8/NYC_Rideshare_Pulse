-- Grain: day x provider. A view: rolls up agg_hourly_demand, so it can never disagree
-- with it and costs no storage. Daily weather comes from dim_weather (full history) and is
-- aggregated separately so it isn't double-counted across providers.
{{ config(materialized='view') }}

with daily as (
    select
        pickup_date,
        any_value(day_name)   as day_name,
        any_value(is_weekend) as is_weekend,
        any_value(is_holiday) as is_holiday,
        provider,
        sum(trips)            as trips,
        sum(fare_trips)       as fare_trips,
        sum(gross_fare)       as gross_fare,
        sum(driver_pay)       as driver_pay,
        sum(tips)             as tips,
        sum(distance_trips)   as distance_trips,
        sum(trip_miles)       as trip_miles,
        sum(wait_trips)       as wait_trips,
        sum(wait_seconds)     as wait_seconds,
        sum(shared_trips)     as shared_trips,
        sum(congestion_surcharges) as congestion_surcharges,
        sum(cbd_congestion_fees)   as cbd_congestion_fees
    from {{ ref('agg_hourly_demand') }}
    group by pickup_date, provider
),

weather as (
    select
        date(weather_hour)      as weather_date,
        avg(temperature_c)      as avg_temperature_c,
        sum(precipitation_mm)   as precipitation_mm,
        sum(snowfall_cm)        as snowfall_cm
    from {{ ref('dim_weather') }}
    group by 1
)

select
    daily.*,
    safe_divide(gross_fare, fare_trips)          as avg_fare,
    1 - safe_divide(driver_pay, gross_fare)      as take_rate,
    safe_divide(wait_seconds, wait_trips) / 60   as avg_wait_minutes,
    weather.avg_temperature_c,
    weather.precipitation_mm,
    weather.snowfall_cm
from daily
left join weather on weather.weather_date = daily.pickup_date
