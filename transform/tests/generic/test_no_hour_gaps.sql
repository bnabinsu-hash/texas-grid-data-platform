{#-
  Fails when consecutive hourly rows (per group) are more than `max_gap_hours`
  apart - i.e. the pipeline silently dropped part of the time series.
-#}
{% test no_hour_gaps(model, column_name, partition_by=none, max_gap_hours=1) %}
with ordered as (
    select
        {{ column_name }} as ts,
        lag({{ column_name }}) over (
            {% if partition_by %} partition by {{ partition_by }} {% endif %}
            order by {{ column_name }}
        ) as prev_ts
        {% if partition_by %}, {{ partition_by }} {% endif %}
    from {{ model }}
)
select *
from ordered
where prev_ts is not null
  and ts - prev_ts > interval {{ max_gap_hours }} hour
{% endtest %}
