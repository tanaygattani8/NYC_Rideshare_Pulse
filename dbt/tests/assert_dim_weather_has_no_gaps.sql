-- Every NYC wall-clock hour between the first and last observation must exist.
-- Expected hours are generated in UTC and converted with real DST rules, so the
-- spring-forward hour that never happens is not expected, and fall-back's repeated
-- 01:00 collapses to one. Returns the missing hours (fails) if any.
with bounds as (
    select min(hour_utc) as lo, max(hour_utc) as hi
    from {{ source('bronze', 'weather_hourly') }}
),

expected as (
    select distinct datetime(ts, 'America/New_York') as weather_hour
    from bounds, unnest(generate_timestamp_array(lo, hi, interval 1 hour)) as ts
)

select e.weather_hour
from expected as e
left join {{ ref('dim_weather') }} as w on w.weather_hour = e.weather_hour
where w.weather_hour is null
