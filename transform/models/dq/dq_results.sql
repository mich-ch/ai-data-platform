-- dq_results.sql: one row per rule per dbt run -> a HISTORY of data quality over time.
-- Incremental (dbt_project.yml): each run ADDS rows, old rows are never deleted.
-- depends_on: {{ ref('dq_rules') }}

{% set rules = get_dq_rules('dim_hcp') %}

with t as (
    select * from {{ ref('dim_hcp') }}
)

-- one SELECT per rule, stacked with UNION ALL (written by the loop below)
{% for r in rules %}
select
    current_timestamp()                   as checked_at,
    '{{ env_var('PIPELINE_RUN_ID', 'manual') }}' as pipeline_run_id,  -- set by Airflow on Day 8
    '{{ invocation_id }}'                 as dbt_run_id,    -- dbt gives every command a unique id
    'dim_hcp'                             as model_name,
    '{{ r[0] }}'                          as rule_id,
    '{{ r[4] }}'                          as severity,
    count_if(dq_{{ r[0] }})               as failed_rows,   -- rows where the flag is TRUE
    count(*)                              as total_rows,
    round(100 * (1 - count_if(dq_{{ r[0] }}) / nullif(count(*), 0)), 2) as pass_pct
from t
{% if not loop.last %}union all{% endif %}
{% endfor %}