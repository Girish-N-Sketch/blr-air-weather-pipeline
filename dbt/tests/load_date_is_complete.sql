-- When a load date is given, the fact table must hold all 24 hours of it.
{% if var('load_date', none) is not none %}

select count(*) as fact_rows
from {{ ref('fact_hourly_conditions') }}
where date_key = cast(strftime(cast('{{ var("load_date") }}' as date), '%Y%m%d') as integer)
having count(*) != 24 * (select count(*) from {{ ref('dim_location') }})

{% else %}

select 1 where false

{% endif %}
