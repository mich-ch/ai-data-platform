-- infra/08_semantic_access.sql
-- Purpose: let TRANSFORMER_ROLE build semantic views in ACADEMY_DB.SEMANTIC (Day 10),
--          and let ANALYST_ROLE ask Cortex Analyst questions later.
-- Run as: ACCOUNTADMIN. Safe to re-run.

USE ROLE ACCOUNTADMIN;

-- 1) The builder: TRANSFORMER_ROLE creates the semantic view (it already owns the CURATED and DQ tables)
GRANT USAGE ON SCHEMA ACADEMY_DB.SEMANTIC TO ROLE TRANSFORMER_ROLE;
GRANT CREATE SEMANTIC VIEW ON SCHEMA ACADEMY_DB.SEMANTIC TO ROLE TRANSFORMER_ROLE;

-- 2) The consumer: ANALYST_ROLE may use Cortex Analyst (only Analyst, not every AI feature)
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_ANALYST_USER TO ROLE ANALYST_ROLE;

-- 3) Check
SHOW GRANTS ON SCHEMA ACADEMY_DB.SEMANTIC;