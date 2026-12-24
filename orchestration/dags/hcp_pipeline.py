"""hcp_pipeline - the whole HCP/HCO pipeline as one Airflow DAG.

    ingest_hcp_crm ─┐
                    ├─> dbt_build_staging ─> dbt_build_curated ─> report_health
    ingest_hco_file ┘

Every task gets the same PIPELINE_RUN_ID (Airflow's run_id), so the ingestion log,
the dbt run log and the DQ history can be joined into one row per run (DQ.PIPELINE_HEALTH).
"""
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

# 1) Where things live INSIDE the Docker box (see docker-compose.yml)
PROJECT = "/opt/airflow/project"          # your repo, mounted from the laptop
PY = "/home/airflow/pipeline/bin/python"  # the pipeline's own Python (built in the Dockerfile)
DBT = "/home/airflow/pipeline/bin/dbt"

# 2) The one id that ties all steps of a run together. {{ run_id }} is filled in by Airflow
#    when the task starts, e.g. manual__2026-12-24T10:00:00+00:00
RUN_ENV = {"PIPELINE_RUN_ID": "{{ run_id }}"}

# 3) Settings every task gets unless it says otherwise: retry once after 30 seconds
default_args = {"retries": 1, "retry_delay": timedelta(seconds=30)}

with DAG(
    dag_id="hcp_pipeline",
    description="CRM API + HCO file -> RAW -> dbt STAGING -> CURATED/DQ -> health report",
    schedule=None,                     # only when you press Trigger (production: e.g. "0 6 * * *")
    start_date=datetime(2026, 12, 1),
    catchup=False,                     # don't "catch up" on days before today
    max_active_runs=1,                 # never 2 runs at the same time (they'd fight over the same tables)
    default_args=default_args,
    tags=["academy"],
    doc_md=__doc__,                    # shows the text at the top of this file in the Airflow UI
) as dag:

    # 4) Ingestion: the same command you typed on Day 4, now started by Airflow.
    #    append_env=True keeps the box's other variables (Snowflake account, keys) and ADDS ours.
    ingest_hcp = BashOperator(
        task_id="ingest_hcp_crm",
        bash_command=f"cd {PROJECT} && {PY} -m ingestion.run hcp_crm",
        env=RUN_ENV, append_env=True,
    )
    ingest_hco = BashOperator(
        task_id="ingest_hco_file",
        bash_command=f"cd {PROJECT} && {PY} -m ingestion.run hco_file",
        env=RUN_ENV, append_env=True,
    )

    # 5) dbt in 2 steps, so the Airflow grid shows WHICH layer failed.
    #    No retries: a SQL error doesn't fix itself by trying again.
    dbt_staging = BashOperator(
        task_id="dbt_build_staging",
        bash_command=f"cd {PROJECT}/transform && {DBT} build --select resource_type:seed staging",
        env=RUN_ENV, append_env=True, retries=0,
    )
    dbt_curated = BashOperator(
        task_id="dbt_build_curated",
        bash_command=f"cd {PROJECT}/transform && {DBT} build --select curated dq ops",
        env=RUN_ENV, append_env=True, retries=0,
    )

    # 6) The health report ALWAYS runs (trigger_rule="all_done"), even when a step before it failed,
    #    reads DQ.PIPELINE_HEALTH for this run, prints it, and fails if the run failed.
    report = BashOperator(
        task_id="report_health",
        bash_command=f"cd {PROJECT} && {PY} -m quality.report_health",
        env=RUN_ENV, append_env=True, retries=0,
        trigger_rule="all_done",
    )

    # 7) The order: both loads (in parallel) -> staging -> curated -> report
    [ingest_hcp, ingest_hco] >> dbt_staging >> dbt_curated >> report