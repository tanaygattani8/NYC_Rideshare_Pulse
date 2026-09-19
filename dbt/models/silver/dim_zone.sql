-- One row per TLC taxi zone. Renames the lookup's columns to our conventions and flags the
-- two catch-all IDs so analysis can exclude them without dropping trips that reference them.
select
    LocationID                      as zone_id,
    Borough                         as borough,
    Zone                            as zone_name,
    service_zone,
    LocationID not in (264, 265)    as is_known_zone
from {{ ref('taxi_zone_lookup') }}
