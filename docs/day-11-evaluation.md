# Day 11 · Cortex Agent evaluation

Agent: ACADEMY_DB.AI.HCP_STEWARD_AGENT
Run with: python -m ai.evaluate_agent
Results table: ACADEMY_DB.AI.AGENT_EVAL_RESULTS

| Run | eval_run_id | Score | What I changed before this run |
|---|---|---|---|
| 1 | 8b927a92 | 10 / 10 | first run |

Breakdown: data 3/3 · policy 3/3 · both 2/2 · out of scope 2/2.
The agent used the expected tool(s) for every question (tools_ok = TRUE for all 10).

## Failures and what I did
- No failures in run 1.
- Limitation: the grading checks words, not meaning. I read the 10 answers myself: [write "all correct" or note any answer that passed the check but was wrong].

## Hallucination test (C5)
- With the grounding rule: [paste what the agent answered to "What is our travel expense limit for doctors attending a congress?"]
- Without it: [paste what it answered after removing the 2 lines, or "not tested yet"]