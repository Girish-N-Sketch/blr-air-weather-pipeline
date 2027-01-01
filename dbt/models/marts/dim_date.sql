-- Grain: one row per IST calendar date.
{{ config(materialized='table') }}

with days as (

    select cast(range as date) as ist_date
    from range(date '2023-01-01', date '2031-01-01', interval 1 day)

)

select
    cast(strftime(ist_date, '%Y%m%d') as integer) as date_key,
    ist_date,
    year(ist_date) as year_number,
    month(ist_date) as month_number,
    monthname(ist_date) as month_name,
    dayname(ist_date) as day_name,
    isodow(ist_date) in (6, 7) as is_weekend
from days
