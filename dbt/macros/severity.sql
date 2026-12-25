{# Severity of money that may have to be returned. The reason next to it is shown to people. #}
{% macro exposure_severity(amount) -%}
    case when {{ amount }} >= 500 then 'high' when {{ amount }} >= 100 then 'medium' else 'low' end
{%- endmacro %}

{% macro exposure_severity_reason(amount) -%}
    case
        when {{ amount }} >= 500 then 'R$500 or more may be owed'
        when {{ amount }} >= 100 then 'R$100 to R$499.99 may be owed'
        else 'less than R$100 may be owed'
    end
{%- endmacro %}
