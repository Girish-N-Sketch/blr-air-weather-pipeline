-- Grain: one row per location per IST hour.
{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key=['location_key', 'date_key']
) }}

select
    location as location_key,
    cast(strftime(ist_date, '%Y%m%d') as integer) as date_key,
    ist_hour as time_key,
    weather_code,
    observed_at_ist,
    temperature_c,
    relative_humidity_pct,
    precipitation_mm,
    wind_speed_kmh,
    pm2_5_ugm3,
    pm10_ugm3,
    us_aqi,
    current_timestamp as transformed_at
from {{ ref('int_hourly_conditions') }}

{% if is_incremental() %}
-- Only the requested date. Every row for it is deleted and inserted again.
where ist_date = cast('{{ var("load_date") }}' as date)
{% endif %}
