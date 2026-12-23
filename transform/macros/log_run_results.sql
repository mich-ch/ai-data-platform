{#
  log_run_results.sql - saves the outcome of EVERY model, seed and test of a dbt run
  into ACADEMY_DB.DQ.DBT_RUN_RESULTS, so failures can be found later (observability).
  dbt calls these at the END of every run, because dbt_project.yml lists them under on-run-end.
  "results" is a list dbt fills in: one entry per thing it built or tested.
#}

{# 1) Create the log table once (does nothing if it already exists) #}
{% macro create_run_results_table() %}
    create table if not exists {{ target.database }}.DQ.DBT_RUN_RESULTS (
        logged_at        timestamp_ltz,
        pipeline_run_id  varchar,       -- the same id for every step of one pipeline run (Airflow, Day 8)
        dbt_run_id       varchar,       -- dbt's own id for this dbt command
        resource_type    varchar,       -- model, seed or test
        node_name        varchar,       -- e.g. dim_hcp or unique_dim_hcp_hcp_id
        status           varchar,       -- success, error, skipped, pass, fail, warn
        rows_affected    number,
        failures         number,        -- tests: how many rows broke the rule
        execution_secs   number(10, 2),
        message          varchar        -- the error text when something failed
    )
{% endmacro %}


{# 2) Insert one row per result #}
{% macro log_run_results(results) %}
    {%- if not execute or results | length == 0 -%}
        select 1   {# nothing to log (for example while dbt only scans the files) #}
    {%- else -%}
        {%- set rows = [] -%}
        {%- for r in results -%}
            {#- make the error text safe inside '...' : double backslashes and quotes, keep 500 chars -#}
            {%- set msg = (r.message or '') | string | replace('\\', '\\\\') | replace("'", "''") -%}
            {%- set rows_affected = (r.adapter_response or {}).get('rows_affected') -%}
            {%- do rows.append(
                "('" ~ env_var('PIPELINE_RUN_ID', 'manual') ~ "', '" ~ invocation_id ~ "', '"
                ~ r.node.resource_type ~ "', '" ~ r.node.name ~ "', '" ~ r.status ~ "', "
                ~ (rows_affected if rows_affected is not none else 'null') ~ ", "
                ~ (r.failures if r.failures is not none else 'null') ~ ", "
                ~ (r.execution_time | round(2)) ~ ", '" ~ msg[:500] ~ "')"
            ) -%}
        {%- endfor %}
        insert into {{ target.database }}.DQ.DBT_RUN_RESULTS
            (logged_at, pipeline_run_id, dbt_run_id, resource_type, node_name,
             status, rows_affected, failures, execution_secs, message)
        select current_timestamp(), column1, column2, column3, column4,
               column5, column6, column7, column8, column9
        from values
            {{ rows | join(',\n            ') }}
    {%- endif -%}
{% endmacro %}