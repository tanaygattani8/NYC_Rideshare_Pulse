-- Each gold table must have exactly one row per grain. A duplicate would double-count
-- trips in every chart built on it. Returns the duplicated keys (fails) if any.
select 'agg_hourly_demand' as model, cast(row(pickup_hour, provider) as varchar) as grain_key, count(*) as n
from {{ ref('agg_hourly_demand') }}
group by 1, 2
having count(*) > 1

union all

select 'agg_zone_daily', cast(row(pickup_date, zone_id, provider) as varchar), count(*)
from {{ ref('agg_zone_daily') }}
group by 1, 2
having count(*) > 1

union all

select 'agg_trip_distributions', cast(row(month_start, provider, measure, bucket) as varchar), count(*)
from {{ ref('agg_trip_distributions') }}
group by 1, 2
having count(*) > 1

union all

select 'agg_borough_flows', cast(row(month_start, provider, from_area, to_area) as varchar), count(*)
from {{ ref('agg_borough_flows') }}
group by 1, 2
having count(*) > 1
