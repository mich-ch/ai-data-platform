-- infra/04_service_users.sql
-- Purpose: machine users for pipeline components. Key-pair auth, no passwords.
-- Run as: USERADMIN (user) then SECURITYADMIN (grant).
-- The public key is pasted only when running in Snowsight; the repo keeps the placeholder.

USE ROLE USERADMIN;

CREATE USER IF NOT EXISTS SVC_INGEST
  TYPE = SERVICE
  DEFAULT_ROLE = LOADER_ROLE
  DEFAULT_WAREHOUSE = LOAD_WH
  DEFAULT_NAMESPACE = ACADEMY_DB.RAW
  COMMENT = 'Python ingestion framework';

ALTER USER SVC_INGEST SET RSA_PUBLIC_KEY = '<PASTE_PUBLIC_KEY_HERE>';

USE ROLE SECURITYADMIN;
GRANT ROLE LOADER_ROLE TO USER SVC_INGEST;