{# Each folder lands in its own schema (silver, gold, ...). prod and ci use separate DuckDB files,
   so CI needs no schema prefix to stay apart from prod. #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name | trim if custom_schema_name else target.schema }}
{%- endmacro %}
