-- Grain: one row per location per IST calendar date.
-- Rebuilt in full on every run, so it can never drift from the fact table.
--
-- Precipitation at an hour is the total of the hour before it, so a day's sum
-- runs from 23:00 the previous day to 23:00.
-- US AQI: only the highest hourly value is kept. An average of hourly values is
-- not an official daily AQI, so none is calculated.
{{ config(materialized='table') }}

select
    location_key,
    date_key,
    cast(observed_at_ist as date) as ist_date,
    count(*) as hour_count,
    avg(temperature_c) as temperature_mean_c,
    min(temperature_c) as temperature_min_c,
    max(temperature_c) as temperature_max_c,
    avg(relative_humidity_pct) as relative_humidity_mean_pct,
    sum(precipitation_mm) as precipitation_total_mm,
    max(wind_speed_kmh) as wind_speed_max_kmh,
    avg(pm2_5_ugm3) as pm2_5_mean_ugm3,
    max(pm2_5_ugm3) as pm2_5_max_ugm3,
    avg(pm10_ugm3) as pm10_mean_ugm3,
    max(us_aqi) as us_aqi_hourly_max
from {{ ref('fact_hourly_conditions') }}
group by all
