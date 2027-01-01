-- One row per location per hour, unpacked from the raw JSON arrays.
with unpacked as (

    select
        location,
        ist_date as requested_date,
        unnest(from_json(payload -> '$.hourly.time', '["BIGINT"]')) as unix_time,
        unnest(from_json(payload -> '$.hourly.pm2_5', '["DOUBLE"]')) as pm2_5_ugm3,
        unnest(from_json(payload -> '$.hourly.pm10', '["DOUBLE"]')) as pm10_ugm3,
        unnest(from_json(payload -> '$.hourly.us_aqi', '["INTEGER"]')) as us_aqi
    from {{ source('raw', 'api_responses') }}
    where source = 'air_quality'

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
    pm2_5_ugm3,
    pm10_ugm3,
    us_aqi
from converted
