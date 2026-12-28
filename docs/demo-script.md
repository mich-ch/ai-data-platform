# Demo script: HCP data platform (8 minutes)

_What I show, in what order, what I say, and what to do if something breaks. Practise with a timer._

## Before the interview (15 minutes before)

| # | Do | Check |
|---|---|---|
| 1 | Open Docker Desktop. Then `cd C:\Users\Minda\dev\ai-data-platform\orchestration` and `docker compose up -d` | `docker compose ps`: `crm-api` and `airflow` are `running` |
| 2 | Second terminal: `cd C:\Users\Minda\dev\ai-data-platform`, `.\.venv\Scripts\Activate.ps1`, `streamlit run apps/streamlit_app.py` | http://localhost:8501 opens, the 4 tabs load |
| 3 | Ask the agent one warm-up question in the 💬 Ask tab | An answer comes back (this also wakes up the warehouse) |
| 4 | Browser tabs, in this order: app (8501), Airflow (8080), GitHub repo, Snowsight with `docs/demo-queries.sql` open | No tab shows the Snowflake account address on screen |
| 5 | Close email, chat and notifications. Screen-share **one window**, not the whole screen | |
| 6 | Backup: `README.md` on GitHub (diagram + screenshots in `docs/app/`) | Opens without login |

## The 8 minutes

| Min | Show | Say (short version) |
|---|---|---|
| 0:00–1:00 | GitHub README: the diagram | "Doctor and hospital profiles arrive imperfect from a CRM API and a file. I built one governed platform in Snowflake that cleans them, measures their quality, and lets people ask questions in plain English, with numbers and company policy in one answer." |
| 1:00–2:30 | Diagram, left to right | "Python lands the data unchanged in RAW, with a bookmark so each run only loads what's new. dbt builds STAGING and CURATED inside Snowflake: 9 models, 17 tests. Data quality rules live in a CSV, so a steward adds a rule without touching the model. Airflow runs it all with one `pipeline_run_id` through every step." |
| 2:30–3:30 | App, ✅ Data quality tab | "1,027 doctors: 854 OK, 135 with warnings, 38 blocked, mostly because the licence number is missing. Every rule's result is kept per run, so we see the trend." |
| 3:30–5:00 | App, 💬 Ask: *"How many doctors are blocked, and what are we allowed to do with them?"* Open "how I answered" | "The agent has two tools: Cortex Analyst writes SQL against a semantic view, so the number uses the same definition as the dashboard; Cortex Search finds the policy passage. Here it used both: 38, and the policy says no promotional contact. I test it with a 10-question exam stored in a table: 10/10, then 9/10 after a full rebuild." |
| 5:00–6:30 | App, 🚦 Pipeline health: the FAILED run, then the OK run (screenshots 03 and 04 if live is slow) | "When something breaks, anyone sees where and why: this run failed in dbt at `dim_hco`, invalid column, and these models were skipped because of it. I fixed it, re-ran only the failed step, and the same run turned OK." |
| 6:30–7:15 | App, 🧬 Lineage tab | "This lineage comes from Snowflake itself, not from my code: RAW to staging to curated to the semantic view to the agent. If `dim_hco` changes, I see that the agent is affected." |
| 7:15–8:00 | README: Prototype vs production | "It's a prototype on purpose. For production: Streamlit inside Snowflake with each user's own login, CI/CD with dbt tests on every pull request, dev and prod environments, masking on personal data, alerting, and tests that run before tables go live." |

**End with:** "I rebuilt the whole thing from a fresh clone and the numbers matched exactly. Happy to go deeper into any layer."

## If something breaks live

| Problem | Do | Say |
|---|---|---|
| The agent is slow (over 30 s) or errors | Show `docs/app/01_ask.png` | "AI calls depend on the warehouse waking up; here's the same question from my test run." |
| App won't start | Show the README screenshots | "Let me show the screenshots from my last run." |
| Airflow won't open | Skip it; Pipeline health in the app reads Snowflake, not Airflow | "The health data lives in Snowflake, so I don't need Airflow up to show it." |
| Someone asks for a number I don't know | Open Snowsight and query it | "Let me check rather than guess." |

## Numbers to know by heart

1,027 doctors · 153 organisations · 1,679 doctor-organisation links (24 orphans dropped) · 854 OK / 135 WARNING / 38 BLOCKED · 6 DQ rules · 28 duplicate pairs · 9 models, 3 seeds, 17 tests, 29 dbt nodes · 5 Airflow tasks · 2 policy documents, 8 chunks · Analyst 5/5 · Agent 10/10, 9/10 after rebuild · 13 decision records