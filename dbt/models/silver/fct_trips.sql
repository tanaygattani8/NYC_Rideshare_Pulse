{#
  One row per trip, cleaned and typed. Grain: trip.

  How it updates:
    - First build (or --full-refresh): processes everything currently in bronze.
    - `--vars '{month: "2026-05-01"}'`: rebuilds exactly that month. insert_overwrite
      replaces only that month's day-partitions, so re-running a month is safe
      (a TLC restatement overwrites instead of double-counting).
    - Any other run: processes nothing (`where false`). fct_trips changes only when
      told which month, so a plain `dbt build` never rescans bronze by accident.
#}
{#
  copy_partitions: swap finished partitions in via free BigQuery copy jobs instead of a
  MERGE, which bills for reading both the new data and the target (~7.5 GB vs ~3.5 GB).
#}
{{ config(
    materialized='incremental',
    incremental_strategy='insert_overwrite',
    partition_by={'field': 'pickup_date', 'data_type': 'date', 'granularity': 'day', 'copy_partitions': true},
    cluster_by=['pickup_zone_id', 'provider'],
    on_schema_change='fail'
) }}

{% set month = var('month', none) %}

with source as (
    select * from {{ source('bronze', 'fhvhv_raw') }}
    {% if month %}
    where pickup_datetime >= timestamp('{{ month }}')
      and pickup_datetime <  timestamp(date_add(date('{{ month }}'), interval 1 month))
    {% elif is_incremental() %}
    where false
    {% endif %}
)

select
    -- No trip ID exists in TLC data. These 9 columns were verified collision-free on
    -- 22M rows; TO_JSON_STRING keeps nulls from collapsing the key (CONCAT would return NULL).
    farm_fingerprint(to_json_string(struct(
        hvfhs_license_num, dispatching_base_num, request_datetime, pickup_datetime,
        dropoff_datetime, PULocationID, DOLocationID, trip_miles, base_passenger_fare
    )))                                                   as trip_id,

    case hvfhs_license_num
        when 'HV0003' then 'Uber'
        when 'HV0005' then 'Lyft'
        when 'HV0002' then 'Juno'
        when 'HV0004' then 'Via'
    end                                                   as provider,

    -- TLC timestamps are NYC wall-clock time with no zone. DATETIME states that honestly;
    -- TIMESTAMP would claim UTC and let downstream tools "helpfully" shift it by 4-5 hours.
    date(pickup_datetime)                                 as pickup_date,
    datetime(request_datetime)                            as requested_at,
    datetime(on_scene_datetime)                           as on_scene_at,
    datetime(pickup_datetime)                             as picked_up_at,
    datetime(dropoff_datetime)                            as dropped_off_at,

    PULocationID                                          as pickup_zone_id,
    DOLocationID                                          as dropoff_zone_id,

    trip_miles,
    trip_time                                             as trip_seconds,
    timestamp_diff(pickup_datetime, request_datetime, second) as wait_seconds,

    base_passenger_fare,
    tolls,
    bcf                                                   as black_car_fund_fee,
    sales_tax,
    congestion_surcharge,
    airport_fee,
    cbd_congestion_fee,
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
