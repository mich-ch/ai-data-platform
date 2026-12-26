-- ai/01_specialty_ai_check.sql
-- Purpose: can an AI function clean up messy free text? Test AI_CLASSIFY on the CRM's specialty
--          descriptions ("Derm.", " CARDIOLOGY ", "neurology") and compare with the reliable code.
-- Run as: TRANSFORMER_ROLE on AI_WH, in a Snowsight worksheet, one statement at a time.

USE ROLE TRANSFORMER_ROLE;
USE WAREHOUSE AI_WH;
USE SCHEMA ACADEMY_DB.AI;

-- 1) Warm-up: one AI call on a constant. Returns {"labels": ["Dermatology"]}
SELECT AI_CLASSIFY('Derm.', ['Cardiology', 'Dermatology', 'Neurology']) AS result;

-- 2) The distinct (description, code) pairs from RAW: about 60 rows, so about 60 AI calls (cheap)
SELECT DISTINCT
    payload:specialties[0]:description::string AS description,
    payload:specialties[0]:code::string        AS code
FROM ACADEMY_DB.RAW.HCP_PROFILES
WHERE payload:specialties[0]:description IS NOT NULL
ORDER BY code, description;

-- 3) Ask the AI to pick one of the 12 approved specialties for each description, save the answer,
--    and compare it with the name that belongs to the code (from the specialties seed)
CREATE OR REPLACE TABLE ACADEMY_DB.AI.SPECIALTY_AI_CHECK AS
WITH descriptions AS (
    SELECT DISTINCT
        payload:specialties[0]:description::string AS description,
        payload:specialties[0]:code::string        AS code
    FROM ACADEMY_DB.RAW.HCP_PROFILES
    WHERE payload:specialties[0]:description IS NOT NULL
),
classified AS (
    SELECT
        d.description,
        d.code,
        AI_CLASSIFY(
            d.description,
            ['Cardiology', 'Oncology', 'Neurology', 'Endocrinology', 'Dermatology', 'Pediatrics',
             'Gastroenterology', 'Pulmonology', 'Rheumatology', 'General Practice', 'Psychiatry', 'Nephrology'],
            {'task_description': 'Map a specialty typed by a CRM user (maybe abbreviated, upper case or with spaces) to the approved name.'}
        ):labels[0]::string AS ai_specialty
    FROM descriptions d
)
SELECT
    c.description,
    c.code,
    s.specialty_name                         AS expected_specialty,   -- the truth, from the code
    c.ai_specialty,                                                  -- what the AI said
    c.ai_specialty = s.specialty_name        AS ai_correct,
    CURRENT_TIMESTAMP()                      AS checked_at
FROM classified c
LEFT JOIN ACADEMY_DB.STAGING.SPECIALTIES s ON s.specialty_code = c.code;

-- 4) How good was it?
SELECT COUNT(*) AS descriptions, COUNT_IF(ai_correct) AS correct,
       ROUND(100 * COUNT_IF(ai_correct) / COUNT(*), 1) AS accuracy_pct
FROM ACADEMY_DB.AI.SPECIALTY_AI_CHECK;

-- 5) The messy ones, and the AI's answer
SELECT description, code, expected_specialty, ai_specialty, ai_correct
FROM ACADEMY_DB.AI.SPECIALTY_AI_CHECK
WHERE description <> expected_specialty      -- skip the clean ones
ORDER BY ai_correct, code;