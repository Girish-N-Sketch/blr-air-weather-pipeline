-- Grain: one row per location per IST hour.
-- A full outer join keeps unmatched hours, so a test can see them.
-- The next line makes dbt skip this model, and the fact, if the weather code test fails.
-- depends_on: {{ ref('dim_weather_code') }}
select
    coalesce(w.location, a.location) as location,
    coalesce(w.ist_date, a.ist_date) as ist_date,
    coalesce(w.ist_hour, a.ist_hour) as ist_hour,
    coalesce(w.observed_at_ist, a.observed_at_ist) as observed_at_ist,
    w.observed_at_ist is not null as has_weather,
    a.observed_at_ist is not null as has_air_quality,
    w.temperature_c,
    w.relative_humidity_pct,
    w.precipitation_mm,
    w.wind_speed_kmh,
    w.weather_code,
    a.pm2_5_ugm3,
    a.pm10_ugm3,
    a.us_aqi
from {{ ref('stg_weather_hourly') }} as w
full outer join {{ ref('stg_air_quality_hourly') }} as a
    on w.location = a.location
    and w.observed_at_ist = a.observed_at_ist
