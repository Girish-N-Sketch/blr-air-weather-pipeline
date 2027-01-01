-- A test fails when its query returns rows.
{% test has_24_unique_hours(model) %}

select location, ist_date, count(*) as row_count, count(distinct ist_hour) as unique_hours
from {{ model }}
group by location, ist_date
having count(*) != 24 or count(distinct ist_hour) != 24

{% endtest %}
