-- The join must have exactly as many rows as each of its two inputs.
{% test join_keeps_row_counts(model) %}

with counts as (
    select
        (select count(*) from {{ model }}) as joined_rows,
        (select count(*) from {{ ref('stg_weather_hourly') }}) as weather_rows,
        (select count(*) from {{ ref('stg_air_quality_hourly') }}) as air_quality_rows
)

select *
from counts
where joined_rows != weather_rows or joined_rows != air_quality_rows

{% endtest %}
