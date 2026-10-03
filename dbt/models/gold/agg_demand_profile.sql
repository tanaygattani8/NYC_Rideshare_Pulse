-- Grain: month x day-of-week x hour-of-day. Feeds the demand heatmap.
-- Average trips in a typical hour slot (e.g. "Fridays 6 PM in May"), all providers combined.
{{ config(materialized='view') }}

select
    month_start,
    day_of_week,
    any_value(day_name)                                       as day_name,
    hour_of_day,
    sum(trips)                                                as trips,
    count(distinct pickup_hour)                               as hours_observed,
    safe_divide(sum(trips), count(distinct pickup_hour))      as avg_trips_per_hour
from {{ ref('agg_hourly_demand') }}
group by month_start, day_of_week, hour_of_day
