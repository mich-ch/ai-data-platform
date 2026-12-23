{#
  generate_schema_name.sql - decides which schema each model goes into.
  dbt calls this for EVERY model, automatically (you never call it yourself).

  dbt's built-in rule glues names together: STAGING (from profiles.yml) + CURATED = "STAGING_CURATED".
  Our rule: if the folder has a +schema in dbt_project.yml, use exactly that name.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}                     {# 1) no +schema (staging): use STAGING from profiles.yml #}
    {%- else -%}
        {{ custom_schema_name | trim | upper }} {# 2) +schema: CURATED -> exactly CURATED #}
    {%- endif -%}
{%- endmacro %}