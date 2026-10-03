-- Grain: month x provider. The Money page headline.
-- Take rate = 1 - (total driver pay / total rider fare): a ratio of sums, so a busy day
-- weighs more than a quiet one. Averaging daily take rates would get this wrong.
{{ config(materialized='view') }}

select
    month_start,
    provider,
    sum(trips)                                        as trips,
    sum(fare_trips)                                   as fare_trips,
    sum(gross_fare)                                   as gross_fare,
    sum(driver_pay)                                   as driver_pay,
    sum(gross_fare) - sum(driver_pay)                 as platform_revenue,
    1 - safe_divide(sum(driver_pay), sum(gross_fare)) as take_rate
from {{ ref('agg_hourly_demand') }}
group by month_start, provider
