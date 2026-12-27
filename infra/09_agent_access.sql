-- infra/09_agent_access.sql
-- Purpose: let TRANSFORMER_ROLE create and run the Cortex Agent in ACADEMY_DB.AI (Day 11).
-- Run as: ACCOUNTADMIN. Safe to re-run.

USE ROLE ACCOUNTADMIN;

-- 1) Build: the right to create an agent object in the AI schema
GRANT CREATE AGENT ON SCHEMA ACADEMY_DB.AI TO ROLE TRANSFORMER_ROLE;

-- 2) Run: Snowflake's built-in role for agents (agents only, not every AI feature)
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_AGENT_USER TO ROLE TRANSFORMER_ROLE;

-- 3) The agent's Analyst tool needs Analyst access too (CORTEX_AGENT_USER does not include it)
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_ANALYST_USER TO ROLE TRANSFORMER_ROLE;