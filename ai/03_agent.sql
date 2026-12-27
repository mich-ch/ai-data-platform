-- ai/03_agent.sql
-- Purpose: the Cortex Agent HCP_STEWARD_AGENT. It answers questions about HCP data quality
--          with 2 tools: hcp_data (Cortex Analyst on the Day 10 semantic view) and
--          policy_search (the Day 9 Cortex Search service over the policy PDFs).
-- Run as: TRANSFORMER_ROLE on AI_WH, in Snowsight. Re-run after any change (CREATE OR REPLACE).

USE ROLE TRANSFORMER_ROLE;
USE WAREHOUSE AI_WH;
USE SCHEMA ACADEMY_DB.AI;

CREATE OR REPLACE AGENT ACADEMY_DB.AI.HCP_STEWARD_AGENT
  COMMENT = 'Answers HCP data quality questions from the data (Analyst) and the stewardship policies (Search). Day 11'
  PROFILE = '{"display_name": "HCP Data Steward Assistant"}'
  FROM SPECIFICATION
  $$
  # 1) Which AI model plans the steps: auto = Snowflake picks the best available one
  models:
    orchestration: auto

  # 2) Limits per question, so a confused agent can't run (and bill) forever
  orchestration:
    budget:
      seconds: 60
      tokens: 16000

  # 3) Instructions: how to choose tools (orchestration) and how to answer (response)
  instructions:
    orchestration: >
      Use hcp_data for any question about numbers, counts, lists or shares of doctors (HCPs),
      organisations (HCOs), data quality status or DQ rule results.
      Use policy_search for any question about rules, what is allowed, deadlines, or what
      a steward must do. If a question needs both a number and a rule, use both tools.
      Countries are 2-letter ISO codes, for example Greece = GR.
    response: >
      Answer in at most 5 short sentences, in plain English.
      Give the number first when the question asks for one.
      For rules, say which policy and section the rule comes from.
      Only state rules that appear in the policy_search results. If the results do not
      answer the question, say: "The stewardship policies do not cover this." Never guess a rule.
      If the data cannot answer the question, say which data is missing instead of guessing.
    sample_questions:
      - question: "How many doctors are blocked, and what are we allowed to do with them?"
      - question: "How many cardiologists do we have in Greece?"
      - question: "What must a steward do with a record that has licence TBD?"

  # 4) The tools the agent may call
  tools:
    - tool_spec:
        type: "cortex_analyst_text_to_sql"
        name: "hcp_data"
        description: >
          Answers questions about HCP and HCO master data and data quality with SQL:
          counts of doctors by specialty, country, status, DQ status (OK, WARNING, BLOCKED),
          email consent, affiliations to organisations, and DQ rule history.
    - tool_spec:
        type: "cortex_search"
        name: "policy_search"
        description: >
          Searches the two stewardship policies: HCP identity and licence policy (licence rules,
          BLOCKED records, duplicates and merges, specialty, record status, escalation) and
          HCP contact data and consent policy (email, phone, address, consent, withdrawal, retention).

  # 5) What each tool points to (the keys must match the tool names above)
  tool_resources:
    hcp_data:
      semantic_view: "ACADEMY_DB.SEMANTIC.HCP_ANALYTICS"
      execution_environment:
        type: "warehouse"
        warehouse: "AI_WH"
    policy_search:
      search_service: "ACADEMY_DB.AI.POLICY_SEARCH"
      max_results: 4
      title_column: "doc_name"
      id_column: "chunk_id"
  $$;

-- 6) Look at what you built
SHOW AGENTS IN SCHEMA ACADEMY_DB.AI;
DESCRIBE AGENT ACADEMY_DB.AI.HCP_STEWARD_AGENT;