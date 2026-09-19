-- For every month present in bronze, silver must hold exactly the same number of trips.
-- Returns a row (fails) on any mismatch. This is the check that caught Phase 1's silent
-- 13% loss, turned into a permanent test instead of a one-off manual comparison.
with bronze as (
    select date_trunc(date(pickup_datetime), month) as month, count(*) as bronze_rows
    from {{ source('bronze', 'fhvhv_raw') }}
    group by 1
),

silver as (
    select date_trunc(pickup_date, month) as month, count(*) as silver_rows
    from {{ ref('fct_trips') }}
    where pickup_date >= (select min(month) from bronze)
    group by 1
)

select bronze.month, bronze_rows, silver_rows
from bronze
left join silver using (month)
where silver_rows is null or silver_rows != bronze_rows
