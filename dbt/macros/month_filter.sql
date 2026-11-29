{#
  WHERE clause for incremental gold models, driven by --vars '{month: "YYYY-MM-01"}'.
    - month given      -> only that month (bronze holds one month per run; stray trips
                          from other months in a TLC file are left out of gold)
    - no month, incremental run -> nothing, so a plain `dbt build` never rescans silver
    - no month, first build     -> everything currently in silver
#}
{% macro month_filter(date_column) -%}
    {%- set month = var('month', none) -%}
    {%- if month -%}
    where {{ date_column }} >= date '{{ month }}'
      and {{ date_column }} <  date '{{ month }}' + interval 1 month
    {%- elif is_incremental() -%}
    where false
    {%- endif -%}
{%- endmacro %}
