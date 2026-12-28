# AI Data Platform for HCP/HCO master data

A working, end-to-end prototype of a **Snowflake-centred data and AI platform** for healthcare-professional (HCP) and healthcare-organisation (HCO) master data. The source data is deliberately messy: duplicates, missing licences, bad emails and phone numbers, free-text specialties, orphan affiliations.

It goes from a source API and a file, through layered and tested data, to a governed AI assistant that answers questions from both the **data** and the **stewardship policies**, with a small app on top.

> Built in 14 days as a learning and interview project. It's a **prototype**: see [Prototype vs production](#prototype-vs-production).

![The app: ask the agent](docs/app/01_ask.png)

## What it does

| Question a business user asks | What answers it |
|---|---|
| "How many doctors are blocked, and what may we do with them?" | **Cortex Agent** → Cortex Analyst (the number, 38) + Cortex Search (the rule, identity policy section 2) |
| "How many cardiologists do we have in Greece?" | **Cortex Analyst** on the semantic view → SQL → 10 |
| "Is our data getting better or worse?" | **Data quality** tab: rule results per run from `DQ.DQ_RESULTS` |
| "Last night's pipeline failed: where, why, and what's affected?" | **Pipeline health** tab: `DQ.PIPELINE_HEALTH` + skipped dbt models + Snowflake lineage |

## Architecture

```mermaid
flowchart LR
    subgraph SRC["Sources"]
        API["Mock CRM API<br/>(FastAPI, paging, API key)"]
        CSV["HCO CSV file"]
        PDF["Policy PDFs"]
    end
    subgraph ORC["Orchestration (Docker on a laptop)"]
        AF["Airflow DAG<br/>hcp_pipeline"]
    end
    subgraph SF["Snowflake: ACADEMY_DB"]
        RAW["RAW<br/>VARIANT JSON + load metadata<br/>INGEST_LOG"]
        STG["STAGING<br/>typed, cleaned (dbt views)"]
        CUR["CURATED<br/>dim_hcp · dim_hco · hcp_hco<br/>duplicate candidates"]
        DQ["DQ<br/>DQ_RESULTS · DBT_RUN_RESULTS<br/>PIPELINE_HEALTH"]
        SEM["SEMANTIC<br/>HCP_ANALYTICS semantic view"]
        AI["AI<br/>policy chunks · POLICY_SEARCH<br/>HCP_STEWARD_AGENT"]
    end
    APP["Streamlit app<br/>Ask · Data quality · Pipeline health · Lineage"]

    API -->|"Python ingestion<br/>PUT + COPY"| RAW
    CSV --> RAW
    RAW -->|dbt| STG -->|dbt| CUR -->|dbt| DQ
    CUR --> SEM
    PDF -->|"AI_PARSE_DOCUMENT<br/>+ chunking"| AI
    SEM -->|Cortex Analyst| AI
    AF -. "1 ingest, 2 dbt staging,<br/>3 dbt curated, 4 health" .-> RAW
    AI --> APP
    SEM --> APP
    DQ --> APP
```

More detail, with the decisions behind it: [docs/architecture.md](docs/architecture.md).

## Components

| Layer | What | Where in the repo |
|---|---|---|
| Foundation | 4 warehouses (load, transform, AI, ops) + resource monitor, 1 database with 6 schemas, least-privilege roles, 2 key-pair service users | `infra/01` – `infra/04` |
| Sources | Data generator (seed 42: 1,096 HCPs with planted problems, 153 HCOs), mock CRM API | `mock_sources/` |
| Ingestion | Config-driven Python framework: one `sources.yaml` entry per source, REST and file connectors, incremental loads by watermark, every run in `RAW.INGEST_LOG` | `ingestion/` |
| Transformation | dbt Core: 9 models, 3 seeds, 17 tests. STAGING views, CURATED tables, incremental DQ history | `transform/` |
| Data quality | Rules as data (`seeds/dq_rules.csv`), a macro turns each rule into a flag; status OK / WARNING / BLOCKED; results kept per run | `transform/seeds`, `transform/macros`, `transform/models/dq` |
| Observability | One `pipeline_run_id` across ingestion, dbt and DQ; every dbt result logged; `PIPELINE_HEALTH` view: status, failed step, where, why | `transform/macros/log_run_results.sql`, `transform/models/ops` |
| Orchestration | Airflow 3 in Docker, 5 tasks, retries, health report as the final gate | `orchestration/` |
| AI: documents | Policies → PDF → `AI_PARSE_DOCUMENT` → chunks → **Cortex Search** | `ai/policies`, `ai/02_knowledge_base.sql` |
| AI: data | **Semantic view** (4 tables, 2 relationships, 22 dimensions, 9 metrics, synonyms) → **Cortex Analyst** | `semantic/hcp_analytics.sql`, `ai/ask_analyst.py` |
| AI: agent | **Cortex Agent** with both tools and a grounding rule, plus a 10-question evaluation saved per run | `ai/03_agent.sql`, `ai/evaluate_agent.py`, `evaluation/questions.yaml` |
| App | Streamlit: agent chat with sources, DQ dashboard, pipeline health, lineage from `SNOWFLAKE.CORE.GET_LINEAGE` | `apps/streamlit_app.py` |

## Results

| Check | Result |
|---|---|
| HCP records after cleaning and de-duplication | 1,027 (from 1,096 raw) |
| Data quality status | OK 854 · WARNING 135 · BLOCKED 38 (3.7%) |
| Duplicate candidate pairs (licence + name similarity ≥ 85) | 28 |
| AI_CLASSIFY on free-text specialties, against the code | 47 / 47 distinct texts |
| Cortex Analyst, 5 test questions | 5 / 5 |
| Cortex Agent, 10 questions (data, policy, both, out of scope) | 10 / 10, right tools every time |
| 1 Jan 2027: same 10 row counts before and after, 5 green Airflow tasks, agent exam 10/10 (run abc12345)

![Data quality tab](docs/app/02-data-quality.png)

## How to run it

**You need:** a Snowflake account (Enterprise edition, with a payment method for Cortex AI), Python 3.13, Docker Desktop, Git.

1. **Snowflake setup.** Run `infra/01` to `infra/09` in order, in Snowsight. Each file says which role to use at the top. Create key pairs for `SVC_INGEST` and `SVC_TRANSFORM` and keep them outside the repo (for example `~/.snowflake/keys`).
2. **Local setup.**
   ```powershell
   git clone https://github.com/mich-ch/ai-data-platform.git
   cd ai-data-platform
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   copy .env.example .env      # then fill in your account and key paths (never commit .env)
   .\scripts\load_env.ps1
   ```
3. **Run the pipeline.** In `orchestration/`: `docker compose up -d --build`. Open http://localhost:8080 and trigger `hcp_pipeline`.
4. **AI layer.** Run `ai/01_specialty_ai_check.sql`. Then `python -m ai.make_policy_pdfs`, `python -m ai.upload_policies`, `ai/02_knowledge_base.sql`, `semantic/hcp_analytics.sql`, and `ai/03_agent.sql`.
5. **Evaluate and use it.** `python -m ai.evaluate_agent`, then `streamlit run apps/streamlit_app.py`.

Each day's report is in `docs/checks/day-NN.txt`.

## Security

- Service users log in with **key pairs**. No passwords, and no keys in the repo (`.gitignore` blocks `.env*`, `*.p8`, `*.pem`).
- **Least-privilege roles:** the loader can only write RAW. The transformer builds STAGING, CURATED, DQ, SEMANTIC and AI. The analyst role can read only.
- **AI runs under the caller's role.** The agent's SQL and search can only see what that role can see.
- **Cost guards:** auto-suspend warehouses, a resource monitor, an account budget alert for AI, and a time and token budget per agent question.

## Prototype vs production

| Here | In production |
|---|---|
| Airflow and the app run on a laptop | Managed Airflow (or Snowflake Tasks / dbt Projects on Snowflake), **Streamlit in Snowflake** with SSO |
| One environment | Dev / test / prod, deployed by CI from Git, with dbt tests as a gate |
| The agent and app run as `TRANSFORMER_ROLE` | Business roles, row access policies (e.g. per country), `AGENT_ROLE` and `STEWARD_ROLE` with their own grants |
| Word-match evaluation of 10 questions | 50–200 questions, AI-judged correctness and groundedness, run on every change |
| Matching blocks on licence only (28 of 33 planted duplicates found) | Extra blocking keys (address, postcode), steward review UI, survivorship applied |
| Page-number paging in the API connector | Cursor / change-data-capture paging, delete detection |

## Known limitations

- `STEWARD_ROLE` and `AGENT_ROLE` exist but have no grants yet: everything runs as `TRANSFORMER_ROLE`.
- Snowflake-managed MCP server and data metric functions weren't built (time; DMFs aren't available on trial accounts).
- dbt tables go live before their tests run (no blue/green swap).
- Snowflake lineage doesn't show `dq_rules`: dbt reads it when compiling, not in the SQL Snowflake runs.

## Repository layout

```
infra/          Snowflake setup: warehouses, database, roles, users, stages, AI access
mock_sources/   data generator, mock CRM API, generated data
ingestion/      config-driven loaders (sources.yaml, connectors, RAW writer, run log)
transform/      dbt project: seeds, staging, curated, dq, ops (pipeline health)
orchestration/  Dockerfile, docker-compose.yml, Airflow DAG
quality/        health report used as the last Airflow task
ai/             AI_CLASSIFY check, policies, knowledge base, agent, Analyst and agent clients
semantic/       semantic view for Cortex Analyst
evaluation/     agent evaluation questions
apps/           Streamlit app
docs/           architecture, daily check reports, evaluations, screenshots
scripts/        environment loader and daily check scripts
```