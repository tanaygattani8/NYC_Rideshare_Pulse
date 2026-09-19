-- A dbt test passes when its query returns zero rows.
-- This returns a row (fails) if the zone count ever drifts from 265,
-- e.g. a truncated seed file or an accidental filter in dim_zone.
select count(*) as zone_count
from {{ ref('dim_zone') }}
having count(*) != 265
