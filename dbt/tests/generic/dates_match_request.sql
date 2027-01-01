-- The converted IST date must be the date we asked the API for.
{% test dates_match_request(model) %}

select location, requested_date, ist_date, observed_at_ist
from {{ model }}
where ist_date != requested_date

{% endtest %}
