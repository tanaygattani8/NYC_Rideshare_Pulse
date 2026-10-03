{#
  Trip-level silver table: the newest 6 months of stg_trips, materialized for ML training
  and drill-down. Grain: trip. Historical months are never written here; gold builds them
  straight from stg_trips, so the backfill doesn't pay to write and then delete them.

  Driven month by month by pipeline/backfill.py via --vars '{month: "YYYY-MM-01"}', which
  also deletes partitions older than the 6-month window (whole-partition deletes bill 0 bytes).
  insert_overwrite replaces only that month's partitions, so re-running a month is safe.
  copy_partitions swaps them in with free copy jobs instead of a MERGE that bills ~2x.
#}
{{ config(
    materialized='incremental',
    incremental_strategy='insert_overwrite',
    partition_by={'field': 'pickup_date', 'data_type': 'date', 'granularity': 'day', 'copy_partitions': true},
    cluster_by=['pickup_zone_id', 'provider'],
    on_schema_change='fail'
) }}

select * from {{ ref('stg_trips') }}
{{ month_filter('pickup_date') }}
