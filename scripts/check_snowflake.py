"""Run the Snowflake checks for a given fast-track day and print the results."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make 'ingestion' importable
from ingestion.snowflake_conn import get_connection  # noqa: E402

# Which service user runs a check. Each one only sees what its role is allowed to see.
PROFILES = {
    "ingest": {},  # SVC_INGEST / LOADER_ROLE (the defaults in .env)
    "transform": {"user_env": "SNOWFLAKE_TRANSFORM_USER", "key_env": "SNOWFLAKE_TRANSFORM_KEY_PATH",
                  "role": "TRANSFORMER_ROLE", "warehouse": "TRANSFORM_WH"},
}

# day -> list of (title, SQL) or (title, SQL, profile). Without a profile, "ingest" is used.
CHECKS = {
    2: [
        ("Session context",
         "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_REGION(), CURRENT_VERSION()"),
        ("Schemas visible to LOADER_ROLE", "SHOW SCHEMAS IN DATABASE ACADEMY_DB"),
        ("Grants to LOADER_ROLE", "SHOW GRANTS TO ROLE LOADER_ROLE"),
    ],
    3: [
        ("Rows per RAW table and batch",
         "SELECT 'HCP_PROFILES' AS tbl, _source, _batch_id, COUNT(*) AS rows_loaded, MAX(_loaded_at) AS loaded_at "
         "FROM ACADEMY_DB.RAW.HCP_PROFILES GROUP BY 1, 2, 3 "
         "UNION ALL SELECT 'HCO_PROFILES', _source, _batch_id, COUNT(*), MAX(_loaded_at) "
         "FROM ACADEMY_DB.RAW.HCO_PROFILES GROUP BY 1, 2, 3"),
        ("Sample HCP payloads",
         "SELECT payload:hcp_id::string, payload:name.last::string, "
         "payload:specialties[0].description::string, payload:address.country::string "
         "FROM ACADEMY_DB.RAW.HCP_PROFILES LIMIT 5"),
        ("Files in the landing stage", "LIST @ACADEMY_DB.RAW.LANDING"),
    ],
    4: [
        ("Ingestion runs",
         "SELECT source, status, rows_extracted, rows_loaded, watermark_from, watermark_to, "
         "started_at, LEFT(error_message, 80) AS error FROM ACADEMY_DB.RAW.INGEST_LOG ORDER BY started_at"),
        ("Rows per RAW table and source",
         "SELECT 'HCP_PROFILES' AS tbl, _source, COUNT(*) AS rows_total, COUNT(DISTINCT _batch_id) AS batches "
         "FROM ACADEMY_DB.RAW.HCP_PROFILES GROUP BY 1, 2 "
         "UNION ALL SELECT 'HCO_PROFILES', _source, COUNT(*), COUNT(DISTINCT _batch_id) "
         "FROM ACADEMY_DB.RAW.HCO_PROFILES GROUP BY 1, 2"),
    ],
    5: [
        ("dbt session", "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE()", "transform"),
        ("Objects dbt built in STAGING",
         "SELECT table_name, table_type, row_count, table_owner FROM ACADEMY_DB.INFORMATION_SCHEMA.TABLES "
         "WHERE table_schema = 'STAGING' ORDER BY table_name", "transform"),
        ("Row counts: RAW vs STAGING",
         "SELECT 'raw HCP rows' AS what, COUNT(*) AS n FROM ACADEMY_DB.RAW.HCP_PROFILES "
         "UNION ALL SELECT 'stg_hcp (one per HCP)', COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCP "
         "UNION ALL SELECT 'stg_hcp_affiliations', COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCP_AFFILIATIONS "
         "UNION ALL SELECT 'raw HCO rows', COUNT(*) FROM ACADEMY_DB.RAW.HCO_PROFILES "
         "UNION ALL SELECT 'stg_hco (one per HCO)', COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCO", "transform"),
        ("Standardisation worked: country and status values",
         "SELECT 'country' AS attr, country_code AS value, COUNT(*) AS n FROM ACADEMY_DB.STAGING.STG_HCP GROUP BY 1, 2 "
         "UNION ALL SELECT 'status', status, COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCP GROUP BY 1, 2 "
         "ORDER BY 1, 3 DESC", "transform"),
        ("Flagged, not deleted: invalid emails",
         "SELECT email_is_valid, COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCP GROUP BY 1", "transform"),
    ],
    6: [
        ("Tables dbt built in CURATED",
         "SELECT table_name, table_type, row_count, table_owner FROM ACADEMY_DB.INFORMATION_SCHEMA.TABLES "
         "WHERE table_schema = 'CURATED' ORDER BY table_name", "transform"),
        ("Row counts: STAGING vs CURATED",
         "SELECT 'stg_hcp' AS what, COUNT(*) AS n FROM ACADEMY_DB.STAGING.STG_HCP "
         "UNION ALL SELECT 'dim_hcp', COUNT(*) FROM ACADEMY_DB.CURATED.DIM_HCP "
         "UNION ALL SELECT 'stg_hco', COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCO "
         "UNION ALL SELECT 'dim_hco', COUNT(*) FROM ACADEMY_DB.CURATED.DIM_HCO "
         "UNION ALL SELECT 'stg_hcp_affiliations', COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCP_AFFILIATIONS "
         "UNION ALL SELECT 'hcp_hco (known orgs only)', COUNT(*) FROM ACADEMY_DB.CURATED.HCP_HCO "
         "UNION ALL SELECT 'hcp_duplicate_candidates', COUNT(*) FROM ACADEMY_DB.CURATED.HCP_DUPLICATE_CANDIDATES", "transform"),
        ("DQ status per table",
         "SELECT 'dim_hcp' AS tbl, dq_status, COUNT(*) AS n FROM ACADEMY_DB.CURATED.DIM_HCP GROUP BY 1, 2 "
         "UNION ALL SELECT 'dim_hco', dq_status, COUNT(*) FROM ACADEMY_DB.CURATED.DIM_HCO GROUP BY 1, 2 "
         "ORDER BY 1, 2", "transform"),
        ("Sample duplicate candidates",
         "SELECT hcp_id, duplicate_hcp_id, license_number, name_a, name_b, name_similarity "
         "FROM ACADEMY_DB.CURATED.HCP_DUPLICATE_CANDIDATES ORDER BY name_similarity LIMIT 10", "transform"),
    ],
    7: [
        ("Active DQ rules (from the dq_rules seed)",
         "SELECT rule_id, model_name, column_name, check_type, severity, is_active "
         "FROM ACADEMY_DB.STAGING.DQ_RULES ORDER BY rule_id", "transform"),
        ("dim_hcp DQ status",
         "SELECT dq_status, COUNT(*) AS n FROM ACADEMY_DB.CURATED.DIM_HCP GROUP BY 1 ORDER BY 1", "transform"),
        ("DQ history: one row per rule per run",
         "SELECT checked_at, dbt_run_id, rule_id, severity, failed_rows, total_rows, pass_pct "
         "FROM ACADEMY_DB.DQ.DQ_RESULTS ORDER BY checked_at, rule_id", "transform"),
        ("Run log: results per dbt run",
         "SELECT dbt_run_id, MIN(logged_at) AS logged_at, COUNT(*) AS nodes, "
         "COUNT_IF(status IN ('success', 'pass')) AS ok, COUNT_IF(status IN ('error', 'fail')) AS failed, "
         "COUNT_IF(status = 'skipped') AS skipped, COUNT_IF(status = 'warn') AS warned "
         "FROM ACADEMY_DB.DQ.DBT_RUN_RESULTS GROUP BY 1 ORDER BY 2", "transform"),
        ("Run log: anything that did not succeed",
         "SELECT logged_at, node_name, resource_type, status, LEFT(message, 100) AS message "
         "FROM ACADEMY_DB.DQ.DBT_RUN_RESULTS WHERE status NOT IN ('success', 'pass') "
         "ORDER BY logged_at DESC LIMIT 20", "transform"),
    ],
        8: [
        ("Ingestion log: runs started by Airflow",
         "SELECT pipeline_run_id, source, status, rows_loaded, started_at, LEFT(error_message, 80) AS error "
         "FROM ACADEMY_DB.RAW.INGEST_LOG WHERE pipeline_run_id IS NOT NULL ORDER BY started_at DESC LIMIT 20"),
        ("Pipeline health: one row per Airflow run",
         "SELECT pipeline_run_id, pipeline_status, failed_step, LEFT(failed_where, 60) AS failed_where, "
         "sources_run, ingest_retries, rows_loaded, dbt_nodes, dbt_failed, dbt_skipped, dbt_warned, "
         "dq_blocked_flags, dq_warning_flags "
         "FROM ACADEMY_DB.DQ.PIPELINE_HEALTH ORDER BY started_at DESC LIMIT 10", "transform"),
        ("Run log: dbt commands per pipeline run",
         "SELECT pipeline_run_id, COUNT(DISTINCT dbt_run_id) AS dbt_commands, COUNT(*) AS nodes, "
         "COUNT_IF(status IN ('error', 'fail')) AS failed, COUNT_IF(status = 'skipped') AS skipped "
         "FROM ACADEMY_DB.DQ.DBT_RUN_RESULTS WHERE pipeline_run_id <> 'manual' "
         "GROUP BY 1 ORDER BY MIN(logged_at) DESC LIMIT 10", "transform"),
        ("Objects in DQ",
         "SELECT table_name, table_type FROM ACADEMY_DB.INFORMATION_SCHEMA.TABLES "
         "WHERE table_schema = 'DQ' ORDER BY table_name", "transform"),
    ],
        9: [
        ("Objects in the AI schema",
         "SELECT table_name, table_type, row_count FROM ACADEMY_DB.INFORMATION_SCHEMA.TABLES "
         "WHERE table_schema = 'AI' ORDER BY table_name", "transform"),
        ("AI_CLASSIFY vs the specialty code",
         "SELECT COUNT(*) AS descriptions, COUNT_IF(ai_correct) AS correct, "
         "ROUND(100 * COUNT_IF(ai_correct) / COUNT(*), 1) AS accuracy_pct "
         "FROM ACADEMY_DB.AI.SPECIALTY_AI_CHECK", "transform"),
        ("AI_CLASSIFY mistakes (if any)",
         "SELECT description, code, expected_specialty, ai_specialty "
         "FROM ACADEMY_DB.AI.SPECIALTY_AI_CHECK WHERE NOT ai_correct OR ai_correct IS NULL", "transform"),
        ("Policy documents and chunks",
         "SELECT d.doc_name, d.page_count, LENGTH(d.content) AS characters, COUNT(c.chunk_id) AS chunks "
         "FROM ACADEMY_DB.AI.POLICY_DOCUMENTS d LEFT JOIN ACADEMY_DB.AI.POLICY_CHUNKS c USING (doc_name) "
         "GROUP BY 1, 2, 3 ORDER BY 1", "transform"),
        ("Cortex Search: 'doctor with no licence number?'",
         "SELECT r.value:doc_name::string AS doc_name, LEFT(r.value:chunk::string, 160) AS passage "
         "FROM TABLE(FLATTEN(PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW('ACADEMY_DB.AI.POLICY_SEARCH', "
         "'{\"query\": \"What do we do with a doctor who has no licence number?\", "
         "\"columns\": [\"chunk\", \"doc_name\"], \"limit\": 2}'))['results'])) r", "transform"),
    ],
        10: [
        ("Semantic views",
         "SHOW SEMANTIC VIEWS IN SCHEMA ACADEMY_DB.SEMANTIC", "transform"),
        ("Semantic view: doctors per DQ status",
         "SELECT dq_status, AGG(doctor_count) AS doctors FROM ACADEMY_DB.SEMANTIC.HCP_ANALYTICS "
         "GROUP BY dq_status ORDER BY dq_status", "transform"),
        ("Semantic view: blocked doctors per specialty (top 5)",
         "SELECT specialty, AGG(blocked_doctor_count) AS blocked FROM ACADEMY_DB.SEMANTIC.HCP_ANALYTICS "
         "GROUP BY specialty ORDER BY blocked DESC NULLS LAST LIMIT 5", "transform"),
        ("Semantic view: organisations with most current doctors (top 5)",
         "SELECT hco_name, AGG(affiliated_doctor_count) AS doctors FROM ACADEMY_DB.SEMANTIC.HCP_ANALYTICS "
         "WHERE is_current_affiliation GROUP BY hco_name ORDER BY doctors DESC LIMIT 5", "transform"),
    ],
        11: [
        ("Agents",
         "SHOW AGENTS IN SCHEMA ACADEMY_DB.AI", "transform"),
        ("Agent evaluation: score per run",
         "SELECT eval_run_id, MIN(evaluated_at)::string AS run_at, COUNT(*) AS questions, "
         "COUNT_IF(passed) AS passed FROM ACADEMY_DB.AI.AGENT_EVAL_RESULTS "
         "GROUP BY eval_run_id ORDER BY run_at", "transform"),
        ("Agent evaluation: latest run, per question",
         "SELECT question_id, category, passed, answer_ok, tools_ok, tools_used, LEFT(answer, 120) AS answer "
         "FROM ACADEMY_DB.AI.AGENT_EVAL_RESULTS "
         "QUALIFY eval_run_id = FIRST_VALUE(eval_run_id) OVER (ORDER BY evaluated_at DESC) "
         "ORDER BY question_id", "transform"),
    ],
        12: [
        ("Pipeline health: last 5 runs",
         "SELECT pipeline_run_id, pipeline_status, failed_step, failed_where, dbt_nodes, dbt_failed, dbt_skipped "
         "FROM ACADEMY_DB.DQ.PIPELINE_HEALTH ORDER BY started_at DESC LIMIT 5", "transform"),
        ("Pipeline health: runs with an empty failed_where (should be 0 after the fix)",
         "SELECT COUNT(*) AS empty_failed_where FROM ACADEMY_DB.DQ.PIPELINE_HEALTH WHERE failed_where = ''", "transform"),
        ("App tab 2: latest DQ rule results",
         "SELECT rule_id, severity, failed_rows, total_rows FROM ACADEMY_DB.DQ.DQ_RESULTS "
         "QUALIFY checked_at = MAX(checked_at) OVER () ORDER BY failed_rows DESC", "transform"),
    ],
        13: [
        ("Clean run fingerprint: rows per dbt object (compare with the numbers before the clean run)",
         "SELECT 'STAGING.STG_HCP' AS object, COUNT(*) AS row_count FROM ACADEMY_DB.STAGING.STG_HCP "
         "UNION ALL SELECT 'STAGING.STG_HCP_AFFILIATIONS', COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCP_AFFILIATIONS "
         "UNION ALL SELECT 'STAGING.STG_HCO', COUNT(*) FROM ACADEMY_DB.STAGING.STG_HCO "
         "UNION ALL SELECT 'CURATED.DIM_HCP', COUNT(*) FROM ACADEMY_DB.CURATED.DIM_HCP "
         "UNION ALL SELECT 'CURATED.DIM_HCO', COUNT(*) FROM ACADEMY_DB.CURATED.DIM_HCO "
         "UNION ALL SELECT 'CURATED.HCP_HCO', COUNT(*) FROM ACADEMY_DB.CURATED.HCP_HCO "
         "UNION ALL SELECT 'CURATED.HCP_DUPLICATE_CANDIDATES', COUNT(*) FROM ACADEMY_DB.CURATED.HCP_DUPLICATE_CANDIDATES "
         "UNION ALL SELECT 'DIM_HCP status ' || dq_status, COUNT(*) FROM ACADEMY_DB.CURATED.DIM_HCP GROUP BY dq_status "
         "ORDER BY object", "transform"),
        ("Objects created by the clean run (dbt objects should show today's date)",
         "SELECT table_schema, table_name, table_type, created::date AS created_on "
         "FROM ACADEMY_DB.INFORMATION_SCHEMA.TABLES "
         "WHERE table_schema IN ('STAGING', 'CURATED') OR table_name = 'PIPELINE_HEALTH' "
         "ORDER BY table_schema, table_name", "transform"),
        ("Pipeline health: last 3 runs",
         "SELECT pipeline_run_id, pipeline_status, failed_step, dbt_nodes, dbt_failed, rows_loaded "
         "FROM ACADEMY_DB.DQ.PIPELINE_HEALTH ORDER BY started_at DESC LIMIT 3", "transform"),
        ("Agent evaluation: score per run (the clean run adds one)",
         "SELECT eval_run_id, MIN(evaluated_at)::string AS run_at, COUNT_IF(passed) AS passed, COUNT(*) AS questions "
         "FROM ACADEMY_DB.AI.AGENT_EVAL_RESULTS GROUP BY eval_run_id ORDER BY run_at", "transform"),
    ],
            # Day 14: the failure demo (a FAILED run that recovered), and the state the demo shows
        14: [
        ("Pipeline health: last 5 runs (the failure demo run should be OK after the recovery)",
         "SELECT pipeline_run_id, pipeline_status, failed_step, failed_where, dbt_failed, dbt_skipped "
         "FROM ACADEMY_DB.DQ.PIPELINE_HEALTH ORDER BY started_at DESC LIMIT 5", "transform"),
        ("Failure demo in the run log: dim_hco attempts in the newest run (expect an error, then a success)",
         "SELECT node_name, status, LEFT(message, 80) AS message, logged_at::string AS logged_at "
         "FROM ACADEMY_DB.DQ.DBT_RUN_RESULTS "
         "WHERE node_name = 'dim_hco' AND pipeline_run_id = "
         "(SELECT pipeline_run_id FROM ACADEMY_DB.DQ.PIPELINE_HEALTH ORDER BY started_at DESC LIMIT 1) "
         "ORDER BY logged_at", "transform"),
        ("Demo numbers: doctors per DQ status through the semantic view",
         "SELECT dq_status, AGG(doctor_count) AS doctors FROM ACADEMY_DB.SEMANTIC.HCP_ANALYTICS "
         "GROUP BY dq_status ORDER BY doctors DESC", "transform"),
        ],
}


def connect(profile: str):
    p = PROFILES[profile]
    if not p:
        return get_connection()
    return get_connection(role=p["role"], warehouse=p["warehouse"],
                          user=os.environ[p["user_env"]], key_path=os.environ[p["key_env"]])


def run(day: int) -> None:
    checks = CHECKS.get(day)
    if not checks:
        print(f"No Snowflake checks defined for day {day}.")
        return
    conns = {}
    try:
        for check in checks:
            title, sql = check[0], check[1]
            profile = check[2] if len(check) > 2 else "ingest"
            print(f"\n--- {title} [{profile}] ---\n{sql}")
            try:
                if profile not in conns:
                    conns[profile] = connect(profile)
                cur = conns[profile].cursor()
                cur.execute(sql)
                print(" | ".join(col[0] for col in cur.description))
                for row in cur.fetchall():
                    print(" | ".join(str(v) for v in row))
            except Exception as exc:  # report and continue with the next check
                print(f"ERROR: {exc}")
    finally:
        for c in conns.values():
            c.close()


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 0)