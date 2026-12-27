"""Run the agent's exam: the 10 questions in evaluation/questions.yaml.

    python -m ai.evaluate_agent

For each question: ask the agent, check the answer against the expected words and tools,
print a scorecard, and save every result to ACADEMY_DB.AI.AGENT_EVAL_RESULTS (history).
"""
import json
import uuid
from pathlib import Path

import yaml

from ai.ask_agent import connect, run_agent, summarize

QUESTIONS = Path(__file__).resolve().parent.parent / "evaluation" / "questions.yaml"

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS ACADEMY_DB.AI.AGENT_EVAL_RESULTS (
    eval_run_id STRING, evaluated_at TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    question_id STRING, category STRING, question STRING,
    answer STRING, tools_used STRING, expected_tools STRING,
    answer_ok BOOLEAN, tools_ok BOOLEAN, passed BOOLEAN)
"""


def grade(q: dict, s: dict) -> tuple[bool, bool]:
    # 1) Answer check: all "expect_all" words, and at least one "expect_any" word (if given)
    text = s["answer"].lower()
    ok_all = all(w.lower() in text for w in q.get("expect_all", []))
    ok_any = not q.get("expect_any") or any(w.lower() in text for w in q["expect_any"])
    # 2) Tool check: the agent used every tool we expected (extra tools are allowed)
    tools_ok = set(q.get("tools", [])) <= set(s["tools"])
    return ok_all and ok_any, tools_ok


def main() -> None:
    questions = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    run_id = str(uuid.uuid4())[:8]
    with connect() as conn:
        cur = conn.cursor()
        cur.execute(CREATE_TABLE)
        passed = 0
        for q in questions:
            # 3) Ask, summarise, grade
            s = summarize(run_agent(conn, q["question"]))
            answer_ok, tools_ok = grade(q, s)
            ok = answer_ok and tools_ok
            passed += ok
            mark = "PASS" if ok else ("FAIL (answer)" if not answer_ok else "FAIL (tools)")
            print(f"{q['id']} [{q['category']:<12}] {mark:<13} tools={','.join(s['tools']) or 'none'}")
            print(f"      {s['answer'][:160].replace(chr(10), ' ')}")
            # 4) Save the result, so we can compare runs over time (did a change make it better or worse?)
            cur.execute(
                "INSERT INTO ACADEMY_DB.AI.AGENT_EVAL_RESULTS (eval_run_id, question_id, category, question,"
                " answer, tools_used, expected_tools, answer_ok, tools_ok, passed)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (run_id, q["id"], q["category"], q["question"], s["answer"],
                 ",".join(s["tools"]), ",".join(q.get("tools", [])), answer_ok, tools_ok, ok))
        print(f"\nScore: {passed} / {len(questions)}   (eval_run_id {run_id})")


if __name__ == "__main__":
    main()