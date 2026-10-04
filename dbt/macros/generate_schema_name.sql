{#
  dbt's default would name the dataset "<target dataset>_<custom schema>", e.g. "silver_gold".
  We want the medallion datasets named exactly bronze / silver / gold, so use the custom
  schema as-is (falling back to the profile's dataset when a model sets none).
  The `ci` target prefixes everything with ci_, so CI builds can never touch real tables.
  Sources are not affected: CI still reads the real bronze tables, read-only.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ ('ci_' if target.name == 'ci' else '') ~ (custom_schema_name | trim if custom_schema_name else target.schema) }}
{%- endmacro %}
