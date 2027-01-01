{% test both_sources_present(model) %}

select location, observed_at_ist, has_weather, has_air_quality
from {{ model }}
where not has_weather or not has_air_quality

{% endtest %}
