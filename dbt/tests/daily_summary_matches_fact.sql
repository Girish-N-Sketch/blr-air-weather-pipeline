-- Recalculates each day from the fact table and returns any day that differs,
-- or that exists on only one side.
with expected as (

    select
        location_key,
        date_key,
        count(*) as hour_count,
        sum(precipitation_mm) as precipitation_mm,
        avg(pm2_5_ugm3) as pm2_5_mean,
        avg(temperature_c) as temperature_mean,
        max(us_aqi) as us_aqi_max
    from {{ ref('fact_hourly_conditions') }}
    group by all

)

select *
from expected
full outer join {{ ref('mart_daily_summary') }} as summary using (location_key, date_key)
where
    expected.hour_count is distinct from summary.hour_count
    or expected.us_aqi_max is distinct from summary.us_aqi_hourly_max
    -- Decimal sums can differ in the last digits, so allow a tiny gap.
    or abs(expected.precipitation_mm - summary.precipitation_total_mm) > 1e-9
    or abs(expected.pm2_5_mean - summary.pm2_5_mean_ugm3) > 1e-9
    or abs(expected.temperature_mean - summary.temperature_mean_c) > 1e-9
