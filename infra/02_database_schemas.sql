-- infra/02_database_schemas.sql
-- Purpose: the database and one schema per architecture layer.
-- Run as: SYSADMIN. Safe to re-run.

USE ROLE SYSADMIN;

CREATE DATABASE IF NOT EXISTS ACADEMY_DB
  COMMENT = 'AI data platform academy: HCP/HCO domain';

CREATE SCHEMA IF NOT EXISTS ACADEMY_DB.RAW
  COMMENT = 'Data exactly as received from sources, plus load metadata. Append-only, replayable.';

CREATE SCHEMA IF NOT EXISTS ACADEMY_DB.STAGING
  COMMENT = 'Cleaned, typed, deduplicated; one model per source entity; built by dbt';
  
CREATE SCHEMA IF NOT EXISTS ACADEMY_DB.CURATED
  COMMENT = 'Business-ready dimensional model (HCP, HCO, relationships); built by dbt';

CREATE SCHEMA IF NOT EXISTS ACADEMY_DB.SEMANTIC
  COMMENT = 'Semantic views defining business metrics for Cortex Analyst';

CREATE SCHEMA IF NOT EXISTS ACADEMY_DB.DQ
  COMMENT = 'Data quality rules, results and incidents';

CREATE SCHEMA IF NOT EXISTS ACADEMY_DB.AI
  COMMENT = 'Documents, chunks, Cortex Search services and agents';
