{#
  pipeline_health.sql - ONE row per pipeline run (one Airflow run), built from 3 logs:
    RAW.INGEST_LOG      (Python ingestion)  -> did each source load?
    DQ.DBT_RUN_RESULTS  (dbt hook)          -> did each model and test succeed?
    DQ.DQ_RESULTS       (dbt model)         -> how many rows failed the DQ rules?
  They all carry the same pipeline_run_id, which Airflow hands to every task.
  It is a VIEW, so it always shows the latest state, even when the dbt build itself failed.
#}

-- 1) Ingestion: keep only the LAST attempt per source (an Airflow retry that worked counts as OK)
with ingest_attempts as (
    select
        *,
        count(*) over (partition by pipeline_run_id, source) as attempts
    from {{ source('ingest', 'INGEST_LOG') }}
    where pipeline_run_id is not null and pipeline_run_id <> 'manual'
    qualify row_number() over (partition by pipeline_run_id, source order by started_at desc) = 1
),

ingest as (
    select
        pipeline_run_id,
        min(started_at)                                       as started_at,
        max(finished_at)                                      as ingest_finished_at,
        count(*)                                              as sources_run,
        count_if(status = 'FAILED')                           as sources_failed,
        sum(attempts) - count(*)                              as ingest_retries,
        sum(rows_loaded)                                      as rows_loaded,
        listagg(iff(status = 'FAILED', source || ': ' || left(error_message, 150), null), ' | ')
                                                              as ingest_error
    from ingest_attempts
    group by pipeline_run_id
),

-- 2) dbt: keep only the LAST result per model/test (a re-run in Airflow replaces the earlier one)
dbt_last as (
    select *
    from {{ source('dbt_ops', 'DBT_RUN_RESULTS') }}
    where pipeline_run_id <> 'manual'
    qualify row_number() over (partition by pipeline_run_id, node_name order by logged_at desc) = 1
),

dbt as (
    select
        pipeline_run_id,
        max(logged_at)                                        as dbt_finished_at,
        count(*)                                              as dbt_nodes,
        count_if(status in ('error', 'fail'))                 as dbt_failed,
        count_if(status = 'skipped')                          as dbt_skipped,
        count_if(status = 'warn')                             as dbt_warned,
        count_if(node_name = 'dim_hcp')                       as dim_hcp_logged,   -- Day 12 fix: did the curated step log at all?
        listagg(iff(status in ('error', 'fail'), node_name, null), ', ')
                                                              as failed_nodes,
        listagg(iff(status in ('error', 'fail'), left(message, 150), null), ' | ')
                                                              as dbt_error
    from dbt_last
    group by pipeline_run_id
),

-- 3) DQ: the last snapshot of this run, split by severity
dq_last as (
    select *
    from {{ ref('dq_results') }}
    where pipeline_run_id <> 'manual'
    qualify checked_at = max(checked_at) over (partition by pipeline_run_id)
),

dq as (
    select
        pipeline_run_id,
        sum(iff(severity = 'BLOCKED', failed_rows, 0))        as dq_blocked_flags,
        sum(iff(severity = 'WARNING', failed_rows, 0))        as dq_warning_flags
    from dq_last
    group by pipeline_run_id
),

-- 4) Every run id that appears in any of the 3 logs
runs as (
    select pipeline_run_id from ingest
    union
    select pipeline_run_id from dbt
)

-- 5) One row per run: the status and WHERE it failed
select
    runs.pipeline_run_id,
    ingest.started_at,
    coalesce(dbt.dbt_finished_at, ingest.ingest_finished_at) as finished_at,
    case
        when coalesce(ingest.sources_failed, 0) > 0 then 'FAILED'
        when coalesce(dbt.dbt_failed, 0) > 0        then 'FAILED'
        when dbt.pipeline_run_id is null            then 'INCOMPLETE'   -- ingestion ran, dbt never logged
        when coalesce(dbt.dim_hcp_logged, 0) = 0    then 'INCOMPLETE'   -- Day 12 fix: staging logged, curated never did
        when coalesce(dbt.dbt_warned, 0) > 0        then 'WARNING'
        else 'OK'
    end                                                       as pipeline_status,
    case
        when coalesce(ingest.sources_failed, 0) > 0 then 'ingestion'
        when coalesce(dbt.dbt_failed, 0) > 0        then 'dbt'
        when dbt.pipeline_run_id is null            then 'dbt (never logged)'
        when coalesce(dbt.dim_hcp_logged, 0) = 0    then 'dbt curated (never logged)'
    end                                                       as failed_step,
    -- Day 12 fix: Snowflake's LISTAGG over no rows gives '' (not NULL), and coalesce keeps ''.
    -- nullif turns '' into NULL, so coalesce moves on to the dbt value.
    coalesce(nullif(ingest.ingest_error, ''), nullif(dbt.failed_nodes, ''))  as failed_where,
    coalesce(nullif(ingest.ingest_error, ''), nullif(dbt.dbt_error, ''))     as error_message,
    ingest.sources_run,
    ingest.sources_failed,
    ingest.ingest_retries,
    ingest.rows_loaded,
    dbt.dbt_nodes,
    dbt.dbt_failed,
    dbt.dbt_skipped,
    dbt.dbt_warned,
    dq.dq_blocked_flags,
    dq.dq_warning_flags
from runs
left join ingest on ingest.pipeline_run_id = runs.pipeline_run_id
left join dbt    on dbt.pipeline_run_id    = runs.pipeline_run_id
left join dq     on dq.pipeline_run_id     = runs.pipeline_run_id