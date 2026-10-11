-- One row per TLC taxi zone. Renames the lookup's columns to our conventions and flags the
-- two catch-all IDs so analysis can exclude them without dropping trips that reference them.
select
    LocationID                      as zone_id,
    Borough                         as borough,
    Zone                            as zone_name,
    service_zone,
    -- Airports behave like destinations, not neighbourhoods, so they are areas of their own.
    -- Defined once here so every gold table groups areas identically.
    case LocationID
        when 1   then 'Newark Airport'
        when 132 then 'JFK Airport'
        when 138 then 'LaGuardia Airport'
        when 264 then 'Unknown'
        when 265 then 'Outside NYC'
        else Borough
    end                             as area,
    LocationID not in (264, 265)    as is_known_zone
from {{ ref('taxi_zone_lookup') }}
