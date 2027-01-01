-- One row per location per hour, unpacked from the raw JSON arrays.
with unpacked as (

    select
        location,
        ist_date as requested_date,
        unnest(from_json(payload -> '$.hourly.time', '["BIGINT"]')) as unix_time,
        unnest(from_json(payload -> '$.hourly.temperature_2m', '["DOUBLE"]')) as temperature_c,
        unnest(from_json(payload -> '$.hourly.relative_humidity_2m', '["DOUBLE"]'))
            as relative_humidity_pct,
        unnest(from_json(payload -> '$.hourly.precipitation', '["DOUBLE"]')) as precipitation_mm,
        unnest(from_json(payload -> '$.hourly.wind_speed_10m', '["DOUBLE"]')) as wind_speed_kmh,
        unnest(from_json(payload -> '$.hourly.weather_code', '["INTEGER"]')) as weather_code
    from {{ source('raw', 'api_responses') }}
    where source = 'weather'

),

converted as (

    select
        *,
        -- to_timestamp gives an exact instant; timezone() reads it as IST wall-clock time.
        timezone('Asia/Kolkata', to_timestamp(unix_time)) as observed_at_ist
    from unpacked

)

select
    location,
    requested_date,
    cast(observed_at_ist as date) as ist_date,
    hour(observed_at_ist) as ist_hour,
    observed_at_ist,
    temperature_c,
    relative_humidity_pct,
    precipitation_mm,
    wind_speed_kmh,
    weather_code
from converted
