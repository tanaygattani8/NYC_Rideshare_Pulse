-- One row per NYC wall-clock hour. Grain: hour.
-- Join to trips with: date_trunc('hour', picked_up_at) = weather_hour
select
    timezone('America/New_York', hour_utc) as weather_hour,  -- real DST rules; NYC wall-clock like trips
    temperature_2m                          as temperature_c,
    precipitation                           as precipitation_mm,
    rain                                    as rain_mm,
    snowfall                                as snowfall_cm,
    wind_speed_10m                          as wind_speed_kmh,
    weather_code,
    case  -- WMO weather codes, grouped for the dashboard
        when weather_code in (0, 1)                                      then 'Clear'
        when weather_code in (2, 3)                                      then 'Cloudy'
        when weather_code in (45, 48)                                    then 'Fog'
        when weather_code between 51 and 57                              then 'Drizzle'
        when weather_code between 61 and 67 or weather_code in (80, 81, 82) then 'Rain'
        when weather_code between 71 and 77 or weather_code in (85, 86)  then 'Snow'
        when weather_code >= 95                                          then 'Thunderstorm'
    end                                     as weather_condition,
    precipitation >= 0.1                    as is_precipitating,  -- 0.1 mm/h = measurable
    snowfall > 0                            as is_snowing
from {{ source('bronze', 'weather_hourly') }}
-- DST fall-back: two UTC hours both become local 01:00. Keep the first (still-daylight-time) one.
qualify row_number() over (partition by weather_hour order by hour_utc) = 1
