-- infra/06_ingest_log_pipeline_run_id.sql
-- Purpose: give every ingestion run the id of the pipeline run it belongs to (Day 8).
-- Run as: LOADER_ROLE (it owns INGEST_LOG). Safe to re-run.

USE ROLE LOADER_ROLE;
USE WAREHOUSE LOAD_WH;

-- 1) New column; old rows stay NULL (they ran before Airflow existed)
ALTER TABLE ACADEMY_DB.RAW.INGEST_LOG
  ADD COLUMN IF NOT EXISTS pipeline_run_id VARCHAR
  COMMENT 'Airflow run_id of the pipeline run (manual = started by hand)';

-- 2) Check: the new column is at the end
DESCRIBE TABLE ACADEMY_DB.RAW.INGEST_LOG;