# Day 10 · Cortex Analyst evaluation

Date: 2026-12-27
Semantic view: ACADEMY_DB.SEMANTIC.HCP_ANALYTICS
Asked with: python -m ai.ask_analyst

| # | Question | Expected | Analyst's answer | Right? | Note |
|---|---|---|---|---|---|
| 1 | Doctors per DQ status | BLOCKED 38 / OK 854 / WARNING 135 | BLOCKED 38 / OK 854 / WARNING 135 | Yes | Tests the synonym "data quality status" for dq_status |
| 2 | Specialty with most blocked | Endocrinology 7 | Endocrinology 7 | Yes | Tests the metric blocked_doctor_count |
| 3 | Cardiologists in Greece | 10 | 10 | Yes | Tests mapping "cardiologists" to Cardiology and "Greece" to GR |
| 4 | Top 5 orgs, current doctors | Hamburg Pharmacy Riverside first, 30 | Hamburg Pharmacy Riverside 30, Marseille University Hospital North 22, Berlin Pharmacy North 21, Milano Hospital San Marco 20, Larissa Pharmacy Hope 20 | Yes | Tests the join to organisations and the current affiliation filter |
| 5 | Consent + bad email | about 24 | 24 | Yes | Tests two conditions together: consent and email status |

Score: 5 / 5