-- infra/07_cortex_access.sql
-- Purpose: switch on Cortex AI for our account and let TRANSFORMER_ROLE build the AI objects (Day 9).
-- Run as: ACCOUNTADMIN (only it can change account settings). Safe to re-run.
-- Before: a payment card must be on the trial account, or AI functions stay off (guide B1).

USE ROLE ACCOUNTADMIN;

-- 1) Where may AI requests be processed? Look at the current value first.
SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT;

-- 2) Our account is in Zurich (AWS_EU_CENTRAL_2). Not every AI feature runs there,
--    so allow processing in other AWS regions IN EUROPE only (prompts stay in the EU,
--    data stays stored in Zurich, no extra transfer charges).
ALTER ACCOUNT SET CORTEX_ENABLED_CROSS_REGION = 'AWS_EU';

-- 3) AI rights for the role that builds AI objects. Both are given to PUBLIC by default,
--    but we grant them on purpose, so access still works if an admin removes them from PUBLIC.
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE TRANSFORMER_ROLE;
GRANT USE AI FUNCTIONS ON ACCOUNT TO ROLE TRANSFORMER_ROLE;

-- 4) Compute + a place to build: the AI warehouse and the AI schema
GRANT USAGE ON WAREHOUSE AI_WH TO ROLE TRANSFORMER_ROLE;
GRANT USAGE ON SCHEMA ACADEMY_DB.AI TO ROLE TRANSFORMER_ROLE;
GRANT CREATE TABLE, CREATE VIEW, CREATE STAGE, CREATE CORTEX SEARCH SERVICE
      ON SCHEMA ACADEMY_DB.AI TO ROLE TRANSFORMER_ROLE;

-- 5) Check
SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT;
SHOW GRANTS TO ROLE TRANSFORMER_ROLE;