{#
  dbt's default would name the dataset "<target dataset>_<custom schema>", e.g. "silver_gold".
  We want the medallion datasets named exactly bronze / silver / gold, so use the custom
  schema as-is and fall back to the profile's dataset only when a model sets none.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name | trim if custom_schema_name else target.schema }}
{%- endmacro %}
