{#- Convert a UTC timestamp to Texas local wall-clock time. -#}
{% macro to_local(ts_utc) -%}
    timezone('{{ var("local_timezone") }}', {{ ts_utc }})
{%- endmacro %}

{#- Incremental filter: only reprocess the last N days of already-loaded hours. -#}
{% macro incremental_window(column) -%}
    {% if is_incremental() %}
    where {{ column }} >= (
        select max({{ column }}) - interval {{ var("incremental_lookback_days") }} day
        from {{ this }}
    )
    {% endif %}
{%- endmacro %}
