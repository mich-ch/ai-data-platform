"""Print the health of ONE pipeline run and fail if it failed (last task of the Airflow DAG).

    PIPELINE_RUN_ID=<id> python -m quality.report_health
"""
import os
import sys

from ingestion.snowflake_conn import get_connection

# 1) The view built by dbt (models/ops/pipeline_health.sql)
SQL = "SELECT * FROM ACADEMY_DB.DQ.PIPELINE_HEALTH WHERE pipeline_run_id = %s"


def main() -> int:
    # 2) Which run? Airflow sets PIPELINE_RUN_ID for every task of the run
    run_id = os.environ.get("PIPELINE_RUN_ID", "manual")
    # 3) Log in as the dbt robot user: it can read the DQ schema
    with get_connection(role="TRANSFORMER_ROLE", warehouse="TRANSFORM_WH",
                        user=os.environ["SNOWFLAKE_TRANSFORM_USER"],
                        key_path=os.environ["SNOWFLAKE_TRANSFORM_KEY_PATH"]) as conn:
        cur = conn.cursor()
        cur.execute(SQL, (run_id,))
        row = cur.fetchone()
        columns = [c[0].lower() for c in cur.description]
    # 4) No row at all: nothing of this run was logged (for example both loads crashed before logging)
    if row is None:
        print(f"No health row for pipeline run {run_id}: nothing was logged. Check the task logs.")
        return 1
    # 5) Print every column as "name: value", easy to read in the Airflow log
    health = dict(zip(columns, row))
    print(f"Pipeline health for {run_id}")
    for name, value in health.items():
        print(f"  {name:18} {value}")
    # 6) The exit code tells Airflow the result: 0 = green, 1 = red
    if health["pipeline_status"] in ("FAILED", "INCOMPLETE"):
        print(f"\nRUN FAILED in step '{health['failed_step']}' at: {health['failed_where']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())