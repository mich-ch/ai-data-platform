-- infra/05_stages_tables.sql
-- Purpose: landing stage, file format and RAW tables.
-- Run as: LOADER_ROLE, so the ingestion component owns its own objects. Safe to re-run.

USE ROLE LOADER_ROLE;
USE WAREHOUSE LOAD_WH;

-- How Snowflake should read our batch files: one JSON object per line
CREATE FILE FORMAT IF NOT EXISTS ACADEMY_DB.RAW.JSON_FF
  TYPE = JSON
  COMMENT = 'Newline-delimited JSON produced by the ingestion framework';

-- The loading dock: an internal stage (files stored inside Snowflake, encrypted)
CREATE STAGE IF NOT EXISTS ACADEMY_DB.RAW.LANDING
  FILE_FORMAT = ACADEMY_DB.RAW.JSON_FF
  COMMENT = 'Landing area for ingestion batches: <source>/<batch_id>/';

-- RAW table for CRM HCP profiles
CREATE TABLE IF NOT EXISTS ACADEMY_DB.RAW.HCP_PROFILES (
    payload     VARIANT        COMMENT 'Source record exactly as received',
    _source     VARCHAR        COMMENT 'Source system name',
    _file_name  VARCHAR        COMMENT 'Staged file the row came from',
    _batch_id   VARCHAR        COMMENT 'Load run identifier',
    _loaded_at  TIMESTAMP_LTZ  DEFAULT CURRENT_TIMESTAMP() COMMENT 'Load time'
)
COMMENT = 'RAW: CRM HCP profiles, append-only';

CREATE TABLE IF NOT EXISTS ACADEMY_DB.RAW.HCO_PROFILES (
    payload     VARIANT        COMMENT 'Source record exactly as received',
    _source     VARCHAR        COMMENT 'Source system name',
    _file_name  VARCHAR        COMMENT 'Staged file the row came from',
    _batch_id   VARCHAR        COMMENT 'Load run identifier',
    _loaded_at  TIMESTAMP_LTZ  DEFAULT CURRENT_TIMESTAMP() COMMENT 'Load time'
)
COMMENT = 'RAW: CRM HCO profiles, append-only';

-- One row per ingestion run: what happened, how much, up to which watermark
CREATE TABLE IF NOT EXISTS ACADEMY_DB.RAW.INGEST_LOG (
    batch_id        VARCHAR       COMMENT 'Matches _batch_id in RAW tables',
    source          VARCHAR       COMMENT 'Source name from sources.yaml',
    target_table    VARCHAR,
    status          VARCHAR       COMMENT 'STARTED, SUCCESS or FAILED',
    rows_extracted  NUMBER,
    rows_loaded     NUMBER,
    watermark_from  VARCHAR       COMMENT 'Watermark this run started from (null = full/first load)',
    watermark_to    VARCHAR       COMMENT 'Highest watermark seen in this run',
    started_at      TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    finished_at     TIMESTAMP_LTZ,
    error_message   VARCHAR
)
COMMENT = 'Operational log of ingestion runs; drives incremental loads';