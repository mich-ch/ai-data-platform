# Architecture

How the HCP/HCO platform is built, how data and control flow through it, and why it's built this way. The [README](../README.md) has the overview and how to run it.

## 1. The 2-minute version

1. **Ingest:** a config-driven Python framework loads a REST API (incremental, by watermark) and a CSV file into Snowflake **RAW**, exactly as received, and logs every run.
2. **Transform:** dbt builds **STAGING** (typed and cleaned views), then **CURATED** (de-duplicated dimensions and relationships). Data quality rules live in a CSV, and a macro turns each rule into a flag and a status: OK, WARNING or BLOCKED.
3. **Observe:** every step writes the same `pipeline_run_id`. `PIPELINE_HEALTH` joins the ingestion log, the dbt run log and the DQ history, so each run shows its status, failed step, where it failed and why.
4. **Orchestrate:** an Airflow DAG runs ingest → dbt staging → dbt curated → health report, with retries. The health report is the final gate.
5. **AI:** policies are parsed and chunked into **Cortex Search**. A **semantic view** defines metrics once for **Cortex Analyst**. A **Cortex Agent** uses both, with a grounding rule, and is scored on 10 questions.
6. **Use:** a Streamlit app gives the agent chat, a DQ dashboard, pipeline health and lineage.

Everything lives in one governed place, Snowflake. Every AI answer runs under the caller's role.

## 2. Layers

```mermaid
flowchart TB
    subgraph L0["Foundation"]
        WH["LOAD_WH · TRANSFORM_WH · AI_WH · OPS_WH<br/>ACADEMY_RM resource monitor"]
        SEC["Roles: LOADER · TRANSFORMER · ANALYST · STEWARD · AGENT<br/>Service users SVC_INGEST, SVC_TRANSFORM (key pair)"]
    end
    subgraph L1["RAW (append-only, replayable)"]
        R1["HCP_PROFILES · HCO_PROFILES (VARIANT + _source, _batch_id, _loaded_at)"]
        R2["INGEST_LOG (status, rows, watermark, pipeline_run_id)"]
    end
    subgraph L2["STAGING (dbt views)"]
        S1["stg_hcp · stg_hcp_affiliations · stg_hco · seeds"]
    end
    subgraph L3["CURATED (dbt tables)"]
        C1["dim_hcp (dq flags, dq_status, primary org, possible duplicate)<br/>dim_hco · hcp_hco · hcp_duplicate_candidates"]
    end
    subgraph L4["DQ / OPS"]
        D1["DQ_RESULTS (history) · DBT_RUN_RESULTS (run log) · PIPELINE_HEALTH (view)"]
    end
    subgraph L5["SEMANTIC + AI"]
        A1["HCP_ANALYTICS semantic view"]
        A2["POLICY_DOCUMENTS → POLICY_CHUNKS → POLICY_SEARCH"]
        A3["HCP_STEWARD_AGENT · AGENT_EVAL_RESULTS"]
    end
    L1 --> L2 --> L3 --> L4
    L3 --> A1 --> A3
    A2 --> A3
```

| Schema | Owner role | Contract |
|---|---|---|
| RAW | LOADER_ROLE writes, TRANSFORMER_ROLE reads | Data as received. Never updated. Can be replayed |
| STAGING | TRANSFORMER_ROLE (dbt) | One model per source entity, typed, standard codes |
| CURATED | TRANSFORMER_ROLE (dbt) | Business-ready, tested, de-duplicated, with DQ status |
| DQ | TRANSFORMER_ROLE (dbt + hook) | History of rule results and dbt results; pipeline health |
| SEMANTIC | TRANSFORMER_ROLE builds, ANALYST_ROLE reads | Business definitions: one formula per metric |
| AI | TRANSFORMER_ROLE | Documents, chunks, search service, agent, evaluation results |

## 3. One pipeline run

```mermaid
sequenceDiagram
    participant AF as Airflow (run_id = X)
    participant PY as Python ingestion
    participant RAW as RAW + INGEST_LOG
    participant DBT as dbt
    participant DQ as DQ schema
    AF->>PY: ingest_hcp_crm, ingest_hco_file (PIPELINE_RUN_ID=X, retries 1)
    PY->>RAW: PUT + COPY INTO, log run X (rows, watermark, status)
    AF->>DBT: dbt build seeds + staging (PIPELINE_RUN_ID=X)
    AF->>DBT: dbt build curated + dq + ops
    DBT->>DQ: DQ_RESULTS rows for run X, then every result into DBT_RUN_RESULTS (X)
    AF->>DQ: report_health reads PIPELINE_HEALTH for X (runs even after a failure)
    DQ-->>AF: OK / WARNING → green · FAILED / INCOMPLETE → red
```

**Failure handling:** ingestion retries once. When a dbt model fails, dbt skips everything downstream, and the skipped list is the impact. `report_health` always runs (`all_done`) and turns the run red, with the step, the model and the error. Recovery means fixing the model and clearing the failed task. The view keeps the last attempt per model, so the same run turns green.

## 4. The AI layer

```mermaid
flowchart LR
    Q["Question"] --> AG["HCP_STEWARD_AGENT<br/>plans with tool descriptions"]
    AG -->|numbers| AN["hcp_data: Cortex Analyst"]
    AN --> SV["HCP_ANALYTICS semantic view"] --> CUR["CURATED + DQ tables"]
    AG -->|rules| SE["policy_search: Cortex Search"] --> CH["POLICY_CHUNKS"]
    AG --> ANS["Answer with numbers + policy and section<br/>or 'the policies do not cover this'"]
```

- **RAG in this build:** *Retrieval* = Cortex Search returns the best 4 passages. *Augmentation* = the agent puts them into the model's context. *Generation* = the answer. A grounding instruction allows only rules found in the passages.
- **Text-to-SQL:** Cortex Analyst writes SQL from the semantic view, and Snowflake runs it under the caller's role.
- **Evaluation:** 10 fixed questions (3 data, 3 policy, 2 both, 2 out of scope), graded on content and on tool choice, stored per run in `AI.AGENT_EVAL_RESULTS`.

## 5. Security and cost

- Key-pair service users. Secrets stay in `.env` and `~/.snowflake/keys`, never in Git.
- Least-privilege roles per job. AI features granted with Snowflake's narrow database roles (`CORTEX_AGENT_USER`, `CORTEX_ANALYST_USER`).
- Cross-region inference limited to `AWS_EU`, because the account is in Zurich.
- XSMALL warehouses with 60-second auto-suspend, a resource monitor, an account budget for AI spend, and a time and token budget per agent question.

## 6. Decisions (ADRs)

| ID | Decision | Why | Alternatives considered | Status |
|---|---|---|---|---|
| ADR-001 | Snowflake as the central data and AI platform | One governed place for data, compute and AI | Databricks, BigQuery, Postgres + vector DB | Done |
| ADR-002 | Medallion layers RAW / STAGING / CURATED | Clear contracts; RAW can be replayed | Single-layer ELT, Data Vault | Done |
| ADR-003 | One repo, one folder per layer | Simple for one team; one review flow | Repo per component | Done |
| ADR-004 | ELT with dbt Core inside Snowflake | Compute where the data is; tests, docs and lineage as code | pandas transforms, Snowflake Tasks only | Done |
| ADR-005 | Airflow in Docker for orchestration | Industry standard, explicit retries and dependencies | Snowflake Tasks, dbt Projects on Snowflake, Dagster | Done (laptop) |
| ADR-006 | Own config-driven Python ingestion | Shows the fundamentals: paging, watermarks, logging | Openflow, Fivetran, Airbyte | Done; revisit for production |
| ADR-007 | Data quality rules as data (seed + macro) | Stewards add a rule in a CSV, with no model change | Hard-coded SQL checks, data metric functions | Done (DMFs not on trial) |
| ADR-008 | One `pipeline_run_id` through every step | Join ingestion, dbt and DQ logs: where and why a run failed | Airflow logs only | Done |
| ADR-009 | RAG on Cortex Search, no external vector DB | Native, governed, managed embeddings | Pinecone, pgvector | Done |
| ADR-010 | Semantic view as the single definition of metrics | The app, BI and the AI use the same formula | Metrics in each tool, dbt semantic layer | Done |
| ADR-011 | Cortex Agent with grounding rule + stored evaluation | Combine numbers and rules; prove behaviour on every change | LangGraph agent outside Snowflake | Done |
| ADR-012 | Snowflake-managed MCP server | Open interoperability with other agents | Custom MCP server | Deferred (time) |
| ADR-013 | Streamlit app run locally | Fastest path to a demo | Streamlit in Snowflake (production), React | Done; move into Snowflake for production |

## 7. What I'd change for production

1. Environments and CI: dev, test and prod, dbt build and tests on every pull request, deploy the semantic view and agent from Git.
2. Streamlit in Snowflake with SSO, and business roles with row access policies. Give `AGENT_ROLE` and `STEWARD_ROLE` their own grants.
3. Blue/green builds: tables go live only after their tests pass.
4. Better matching (address and postcode blocking) and a steward review flow for duplicate candidates.
5. Alerts on failed runs (Teams or email), not only a red task.
6. A larger AI evaluation set with AI-judged grading, plus per-user AI quotas.