{# Rows of the latest version that loaded completely. #}
{% macro current_batch(table_name) -%}
    _batch_id = (
        select max(batch_id)
        from {{ source('ops', 'load_batch') }}
        where table_name = '{{ table_name }}' and status = 'loaded'
    )
{%- endmacro %}

{# An empty value and a missing value mean the same thing in the source files. #}
{% macro clean(column) -%}
    nullif(trim({{ column }}), '')
{%- endmacro %}

{# A timestamp that the as_of day cannot know about yet is null. #}
{% macro known_by_as_of(column) -%}
    case when {{ column }} < date '{{ var("as_of_date") }}' + 1 then {{ column }} end
{%- endmacro %}
