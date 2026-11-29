-- Cleaned, typed trips straight from bronze. A view: it stores nothing. All trip-level
-- cleaning lives here, once. Gold builds every month from it (bronze holds exactly the month
-- being processed). There is no stored trip-level table: TLC's own files are the archive.
{{ config(materialized='view') }}

with source as (
    select * from {{ source('bronze', 'fhvhv_raw') }}
)

select
    -- No trip ID exists in TLC data. A 64-bit hash of 9 identifying columns (verified
    -- collision-free on 22M rows in the BigQuery era); hash() also accepts NULLs.
    hash(
        hvfhs_license_num, dispatching_base_num, request_datetime, pickup_datetime,
        dropoff_datetime, PULocationID, DOLocationID, trip_miles, base_passenger_fare
    )                                                     as trip_id,

    case hvfhs_license_num
        when 'HV0003' then 'Uber'
        when 'HV0005' then 'Lyft'
        when 'HV0002' then 'Juno'
        when 'HV0004' then 'Via'
    end                                                   as provider,

    -- TLC timestamps are NYC wall-clock time with no zone. A plain TIMESTAMP (no time zone)
    -- states that honestly; TIMESTAMPTZ would claim UTC and invite a 4-5 hour shift.
    cast(pickup_datetime as date)                         as pickup_date,
    cast(request_datetime as timestamp)                   as requested_at,
    cast(on_scene_datetime as timestamp)                  as on_scene_at,
    cast(pickup_datetime as timestamp)                    as picked_up_at,
    cast(dropoff_datetime as timestamp)                   as dropped_off_at,

    PULocationID                                          as pickup_zone_id,
    DOLocationID                                          as dropoff_zone_id,

    trip_miles,
    trip_time                                             as trip_seconds,
    date_diff('second', request_datetime, pickup_datetime) as wait_seconds,

    base_passenger_fare,
    tolls,
    bcf                                                   as black_car_fund_fee,
    sales_tax,
    congestion_surcharge,
    airport_fee,
    -- Column added to TLC files in Jan 2025; the loader adds it as NULL for older months.
    -- NULL there means the fee did not exist yet, i.e. $0 charged.
    coalesce(cbd_congestion_fee, 0)                       as cbd_congestion_fee,
    tips,
    driver_pay,

    shared_request_flag = 'Y'                             as is_shared_request,
    shared_match_flag = 'Y'                               as is_shared_match,
    wav_match_flag = 'Y'                                  as is_wav_match,

    -- Rows are flagged, never dropped, so silver reconciles 1:1 with bronze.
    -- Analysis and ML filter on these (Phase 1 audit: ~0.1% refunds/adjustments).
    base_passenger_fare > 0 and driver_pay >= 0           as has_valid_fare,
    trip_miles > 0 and trip_time > 0                      as has_valid_distance

from source
