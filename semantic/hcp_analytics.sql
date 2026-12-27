-- semantic/hcp_analytics.sql
-- Purpose: the semantic view HCP_ANALYTICS = a business dictionary over CURATED + DQ.
--          It tells Cortex Analyst (and people) what the tables mean, how they join,
--          which words users say, and how each number is calculated.
-- Run as: TRANSFORMER_ROLE on AI_WH, in Snowsight. Re-run after any change (CREATE OR REPLACE).

USE ROLE TRANSFORMER_ROLE;
USE WAREHOUSE AI_WH;
USE SCHEMA ACADEMY_DB.SEMANTIC;

CREATE OR REPLACE SEMANTIC VIEW ACADEMY_DB.SEMANTIC.HCP_ANALYTICS

  -- 1) TABLES: the 4 tables, a short name (alias) for each, their key, and the words people use for them
  TABLES (
    hcp AS ACADEMY_DB.CURATED.DIM_HCP
      PRIMARY KEY (hcp_id)
      WITH SYNONYMS ('doctors', 'HCPs', 'healthcare professionals', 'physicians')
      COMMENT = 'One row per healthcare professional, with data quality flags and status',
    hco AS ACADEMY_DB.CURATED.DIM_HCO
      PRIMARY KEY (hco_id)
      WITH SYNONYMS ('organisations', 'organizations', 'HCOs', 'hospitals', 'clinics', 'pharmacies')
      COMMENT = 'One row per healthcare organisation',
    aff AS ACADEMY_DB.CURATED.HCP_HCO
      WITH SYNONYMS ('affiliations', 'works at', 'employment links')
      COMMENT = 'One row per link between a doctor and an organisation that exists',
    dq AS ACADEMY_DB.DQ.DQ_RESULTS
      WITH SYNONYMS ('data quality history', 'DQ results', 'rule results')
      COMMENT = 'History: one row per DQ rule per pipeline run'
  )

  -- 2) RELATIONSHIPS: how the tables join (the many side REFERENCES the one side)
  RELATIONSHIPS (
    aff_to_hcp AS aff (hcp_id) REFERENCES hcp,
    aff_to_hco AS aff (hco_id) REFERENCES hco
  )

  -- 3) FACTS: row-level numbers that metrics add up
  FACTS (
    hco.beds AS bed_count
      COMMENT = 'Number of beds (organisations with no or bad value: empty)',
    hcp.dq_issues AS dq_issue_count
      COMMENT = 'How many DQ rules this doctor fails',
    dq.failed AS failed_rows
      COMMENT = 'Rows that failed the rule in that run'
  )

  -- 4) DIMENSIONS: the words you group and filter by ("per specialty", "in Greece", "blocked")
  DIMENSIONS (
    hcp.hcp_id AS hcp.hcp_id,
    hcp.doctor_name AS hcp.first_name || ' ' || hcp.last_name
      WITH SYNONYMS ('name', 'doctor', 'HCP name'),
    hcp.specialty AS hcp.primary_specialty
      WITH SYNONYMS ('speciality', 'medical specialty', 'discipline')
      COMMENT = 'Approved specialty name, e.g. Cardiology. Empty when the code is missing',
    hcp.hcp_country AS hcp.country_code
      WITH SYNONYMS ('country', 'doctor country')
      COMMENT = '2-letter ISO code: DE, ES, FR, GB, GR, IT. Greece = GR, Germany = DE, Spain = ES, United Kingdom = GB',
    hcp.hcp_city AS hcp.city
      WITH SYNONYMS ('city', 'town'),
    hcp.hcp_status AS hcp.status
      WITH SYNONYMS ('doctor status', 'record status')
      COMMENT = 'ACTIVE, INACTIVE or PENDING',
    hcp.dq_status AS hcp.dq_status
      WITH SYNONYMS ('data quality status', 'quality status', 'DQ status')
      COMMENT = 'OK, WARNING or BLOCKED. BLOCKED = no licence number, must not be used commercially',
    hcp.has_email_consent AS COALESCE(hcp.email_opt_in, FALSE)
      WITH SYNONYMS ('email consent', 'opted in', 'consented')
      COMMENT = 'TRUE if the doctor agreed to receive promotional email',
    hcp.has_email_problem AS hcp.dq_missing_email OR hcp.dq_invalid_email
      WITH SYNONYMS ('bad email', 'missing or invalid email')
      COMMENT = 'TRUE if the email is missing or not a valid address',
    hcp.is_possible_duplicate AS hcp.possible_duplicate_of IS NOT NULL
      WITH SYNONYMS ('duplicate', 'possible duplicate')
      COMMENT = 'TRUE if another record looks like the same doctor',
    hcp.primary_organisation AS hcp.primary_hco_name
      WITH SYNONYMS ('main organisation', 'primary hospital', 'primary employer'),
    hco.hco_name AS hco.hco_name
      WITH SYNONYMS ('organisation name', 'hospital name'),
    hco.hco_type AS hco.hco_type
      WITH SYNONYMS ('organisation type', 'type of organisation')
      COMMENT = 'Hospital, University Hospital, Private Clinic, Medical Center or Pharmacy',
    hco.hco_country AS hco.country_code
      COMMENT = 'Country of the organisation, 2-letter ISO code',
    hco.hco_city AS hco.city,
    hco.hco_dq_status AS hco.dq_status
      COMMENT = 'OK or WARNING for the organisation record',
    aff.role AS aff.role
      WITH SYNONYMS ('job', 'position'),
    aff.is_primary_affiliation AS aff.is_primary
      COMMENT = 'TRUE for the doctor''s main organisation',
    aff.is_current_affiliation AS aff.is_current
      WITH SYNONYMS ('currently works there', 'current')
      COMMENT = 'TRUE if the link has no end date or ends in the future',
    dq.rule_id AS dq.rule_id
      WITH SYNONYMS ('DQ rule', 'check')
      COMMENT = 'e.g. missing_license, missing_email, invalid_email, missing_specialty, missing_city, invalid_phone',
    dq.severity AS dq.severity
      COMMENT = 'BLOCKED or WARNING',
    dq.check_date AS TO_DATE(dq.checked_at)
      WITH SYNONYMS ('run date', 'date of check')
  )

  -- 5) METRICS: the numbers, defined ONCE, so everybody (and the AI) calculates them the same way
  METRICS (
    hcp.doctor_count AS COUNT(DISTINCT hcp.hcp_id)
      WITH SYNONYMS ('number of doctors', 'how many doctors', 'HCP count'),
    hcp.blocked_doctor_count AS COUNT_IF(hcp.dq_status = 'BLOCKED')
      WITH SYNONYMS ('blocked doctors', 'number of blocked HCPs'),
    hcp.blocked_share_pct AS ROUND(100 * COUNT_IF(hcp.dq_status = 'BLOCKED') / NULLIF(COUNT(*), 0), 1)
      WITH SYNONYMS ('percentage blocked', 'blocked rate')
      COMMENT = 'Percent of doctors with status BLOCKED',
    hcp.avg_dq_issues AS ROUND(AVG(hcp.dq_issues), 2)
      COMMENT = 'Average number of failed DQ rules per doctor',
    hco.organisation_count AS COUNT(DISTINCT hco.hco_id)
      WITH SYNONYMS ('number of organisations', 'number of hospitals'),
    hco.total_beds AS SUM(hco.beds),
    aff.affiliation_count AS COUNT(*)
      WITH SYNONYMS ('number of affiliations', 'number of links'),
    aff.affiliated_doctor_count AS COUNT(DISTINCT aff.hcp_id)
      WITH SYNONYMS ('doctors working there', 'number of affiliated doctors'),
    dq.total_failed_rows AS SUM(dq.failed)
      COMMENT = 'Sum of failed rows. For a current number, filter on the latest check_date'
  )

  COMMENT = 'HCP/HCO master data and data quality, for Cortex Analyst (Day 10)'

  -- 6) Extra instructions for the AI that writes the SQL
  AI_SQL_GENERATION 'Countries are 2-letter ISO codes (Greece = GR). When asked about doctors, count distinct hcp_id. For current data quality numbers use dim_hcp dq_status, and use the DQ history table only for trends over time. Round percentages to 1 decimal.';

-- 7) Look at what you built
SHOW SEMANTIC VIEWS IN SCHEMA ACADEMY_DB.SEMANTIC;
DESCRIBE SEMANTIC VIEW ACADEMY_DB.SEMANTIC.HCP_ANALYTICS;