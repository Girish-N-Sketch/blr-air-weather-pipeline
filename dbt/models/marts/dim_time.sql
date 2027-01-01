-- Grain: one row per hour of the day, in IST.
{{ config(materialized='table') }}

select
    range as time_key,
    printf('%02d:00', range) as hour_label,
    case
        when range < 6 then 'night'
        when range < 12 then 'morning'
        when range < 18 then 'afternoon'
        else 'evening'
    end as part_of_day
from range(24)
