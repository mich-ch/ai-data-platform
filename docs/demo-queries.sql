-- demo-queries.sql: backup queries for the demo. Run as TRANSFORMER_ROLE in Snowsight.
USE ROLE TRANSFORMER_ROLE;
USE WAREHOUSE TRANSFORM_WH;

-- 1) The headline: doctors per data quality status
SELECT dq_status, COUNT(*) AS doctors
FROM ACADEMY_DB.CURATED.DIM_HCP
GROUP BY dq_status ORDER BY doctors DESC;

-- 2) The same number through the semantic view (the definition the agent uses)
SELECT dq_status, AGG(doctor_count) AS doctors
FROM ACADEMY_DB.SEMANTIC.HCP_ANALYTICS
GROUP BY dq_status ORDER BY doctors DESC;

-- 3) Last 5 pipeline runs: status, where it failed, why
SELECT pipeline_run_id, pipeline_status, failed_step, failed_where, LEFT(error_message, 80) AS error
FROM ACADEMY_DB.DQ.PIPELINE_HEALTH
ORDER BY started_at DESC LIMIT 5;

-- 4) The agent's exam, per run
SELECT eval_run_id, MIN(evaluated_at) AS run_at, COUNT_IF(passed) AS passed, COUNT(*) AS questions
FROM ACADEMY_DB.AI.AGENT_EVAL_RESULTS
GROUP BY eval_run_id ORDER BY run_at;