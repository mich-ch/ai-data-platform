-- ai/02_knowledge_base.sql
-- Purpose: turn the 2 policy PDFs into a searchable knowledge base:
--          stage -> parsed text -> chunks -> Cortex Search service.
-- Run as: TRANSFORMER_ROLE on AI_WH. Run part A, then upload the PDFs (python -m ai.upload_policies), then part B.

USE ROLE TRANSFORMER_ROLE;
USE WAREHOUSE AI_WH;
USE SCHEMA ACADEMY_DB.AI;

-- ===== Part A: the place the PDFs go =====

-- A1) An internal stage for documents. SNOWFLAKE_SSE = Snowflake-managed encryption (what AI
--     document functions expect). DIRECTORY keeps a list of the files that SQL can read.
CREATE STAGE IF NOT EXISTS ACADEMY_DB.AI.POLICY_DOCS
  DIRECTORY = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')
  COMMENT = 'Stewardship policy PDFs for the knowledge base (Day 9)';

-- ===== Part B: after the upload =====

-- B1) Which files are on the stage?
SELECT relative_path, size, last_modified FROM DIRECTORY(@ACADEMY_DB.AI.POLICY_DOCS);

-- B2) PARSE: read each PDF with AI_PARSE_DOCUMENT. LAYOUT mode returns Markdown text that keeps the
--     headings (# title, ## sections). One row per document.
CREATE OR REPLACE TABLE ACADEMY_DB.AI.POLICY_DOCUMENTS AS
SELECT
    relative_path                                                        AS file_name,
    REPLACE(relative_path, '.pdf', '')                                   AS doc_name,
    AI_PARSE_DOCUMENT(TO_FILE('@ACADEMY_DB.AI.POLICY_DOCS', relative_path),
                      {'mode': 'LAYOUT'})                                AS parsed,
    parsed:content::string                                               AS content,
    parsed:metadata:pageCount::int                                       AS page_count,
    CURRENT_TIMESTAMP()                                                  AS parsed_at
FROM DIRECTORY(@ACADEMY_DB.AI.POLICY_DOCS)
WHERE relative_path ILIKE '%.pdf';

SELECT doc_name, page_count, LENGTH(content) AS characters, LEFT(content, 300) AS start_of_text
FROM ACADEMY_DB.AI.POLICY_DOCUMENTS;

-- B3) CHUNK: split each document into pieces of at most 800 characters, overlapping by 100,
--     preferring to cut at headings and paragraphs ('markdown'). Each chunk starts with the
--     document name, so a chunk still makes sense on its own.
CREATE OR REPLACE TABLE ACADEMY_DB.AI.POLICY_CHUNKS AS
SELECT
    d.doc_name,
    d.file_name,
    c.index                                                              AS chunk_no,
    d.doc_name || ' / chunk ' || c.index                                 AS chunk_id,
    'Document: ' || d.doc_name || '\n\n' || c.value::string              AS chunk
FROM ACADEMY_DB.AI.POLICY_DOCUMENTS d,
     LATERAL FLATTEN(SNOWFLAKE.CORTEX.SPLIT_TEXT_RECURSIVE_CHARACTER(d.content, 'markdown', 800, 100)) c;

SELECT doc_name, COUNT(*) AS chunks, ROUND(AVG(LENGTH(chunk))) AS avg_chars
FROM ACADEMY_DB.AI.POLICY_CHUNKS GROUP BY 1;

-- B4) INDEX: the Cortex Search service. It embeds every chunk (meaning) AND indexes its words
--     (keywords), and refreshes itself when POLICY_CHUNKS changes (checked once a day).
CREATE OR REPLACE CORTEX SEARCH SERVICE ACADEMY_DB.AI.POLICY_SEARCH
  ON chunk
  ATTRIBUTES doc_name
  WAREHOUSE = AI_WH
  TARGET_LAG = '1 day'
  COMMENT = 'Search over stewardship policies (Day 9)'
AS
SELECT chunk, doc_name, chunk_id, file_name
FROM ACADEMY_DB.AI.POLICY_CHUNKS;

SHOW CORTEX SEARCH SERVICES IN SCHEMA ACADEMY_DB.AI;

-- B5) ASK: test questions. Each returns the 3 best chunks.
SELECT r.value:doc_name::string AS doc_name, r.value:chunk_id::string AS chunk_id,
       LEFT(r.value:chunk::string, 300) AS passage
FROM TABLE(FLATTEN(PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
       'ACADEMY_DB.AI.POLICY_SEARCH',
       '{"query": "What do we do with a doctor who has no licence number?",
         "columns": ["chunk", "doc_name", "chunk_id"], "limit": 3}'))['results'])) r;

SELECT r.value:doc_name::string AS doc_name, LEFT(r.value:chunk::string, 300) AS passage
FROM TABLE(FLATTEN(PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
       'ACADEMY_DB.AI.POLICY_SEARCH',
       '{"query": "Can we send a marketing email to an HCP without consent?",
         "columns": ["chunk", "doc_name"], "limit": 3}'))['results'])) r;

-- B6) FILTER: the same kind of question, but only inside one document (ATTRIBUTES doc_name)
SELECT r.value:doc_name::string AS doc_name, LEFT(r.value:chunk::string, 300) AS passage
FROM TABLE(FLATTEN(PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
       'ACADEMY_DB.AI.POLICY_SEARCH',
       '{"query": "how fast must a steward act?",
         "columns": ["chunk", "doc_name"],
         "filter": {"@eq": {"doc_name": "hcp_identity_policy"}}, "limit": 3}'))['results'])) r;