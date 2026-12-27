"""Ask the Cortex Agent HCP_STEWARD_AGENT one question and show how it answered.

    python -m ai.ask_agent "How many doctors are blocked, and what are we allowed to do with them?"

Prints the answer, which tools the agent used, the SQL it ran, and the policy passages it read.
Used again by ai/evaluate_agent.py (Day 11) and the Streamlit app (Day 12).
"""
import json
import os
import sys

from ingestion.snowflake_conn import get_connection

AGENT = "ACADEMY_DB.AI.HCP_STEWARD_AGENT"


def connect():
    # 1) Log in as the dbt robot user (TRANSFORMER_ROLE owns the agent)
    return get_connection(role="TRANSFORMER_ROLE", warehouse="AI_WH",
                          user=os.environ["SNOWFLAKE_TRANSFORM_USER"],
                          key_path=os.environ["SNOWFLAKE_TRANSFORM_KEY_PATH"])


def run_agent(conn, question: str) -> dict:
    # 2) The question goes in a small JSON message, like a chat app would send it
    body = {"messages": [{"role": "user", "content": [{"type": "text", "text": question}]}]}
    # 3) DATA_AGENT_RUN = "run this agent object" from SQL. It waits and returns the full answer as JSON text.
    cur = conn.cursor()
    cur.execute("SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN(%s, %s)", (AGENT, json.dumps(body)))
    return json.loads(cur.fetchone()[0])


def _walk(node):
    # Helper: visit every dict inside the answer, however deep, so we find SQL and passages
    # without depending on the exact nesting (Snowflake may add fields).
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def summarize(resp: dict) -> dict:
    # 4) Pull the parts we care about out of the answer
    content = resp.get("content", [])
    answer = "\n".join(c.get("text", "") for c in content if c.get("type") == "text").strip()
    tools = [c.get("tool_use", {}).get("name", "?") for c in content if c.get("type") == "tool_use"]
    sql = [d["sql"] for d in _walk(content) if isinstance(d.get("sql"), str)]
    passages = []
    for d in _walk(content):
        if "doc_name" in d or "doc_title" in d:
            title = d.get("doc_name") or d.get("doc_title")
            text = (d.get("chunk") or d.get("text") or "").replace("\n", " ")
            passages.append(f"{title}: {text[:120]}")
    return {"answer": answer, "tools": tools, "sql": sql, "passages": passages,
            "warnings": [w.get("message", "") for w in resp.get("warnings", [])]}


def show(question: str, s: dict) -> None:
    # 5) Print it so you can see the RAG steps: retrieve (passages) -> generate (answer)
    print(f"\nQuestion: {question}")
    print(f"Tools used: {', '.join(s['tools']) or 'none'}")
    for q in s["sql"]:
        print(f"\nSQL (hcp_data):\n{q}")
    if s["passages"]:
        print("\nPolicy passages it read (policy_search):")
        for p in s["passages"][:4]:
            print(f"  - {p}")
    for w in s["warnings"]:
        print(f"\nWarning: {w}")
    print(f"\nAnswer:\n{s['answer']}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python -m ai.ask_agent "your question"')
    question = " ".join(sys.argv[1:])
    with connect() as conn:
        resp = run_agent(conn, question)
        # 6) Save the full raw answer, so you can open it and see every step.
        #    The agent_runs folder is in .gitignore: raw answers stay on your laptop.
        os.makedirs("agent_runs", exist_ok=True)
        with open("agent_runs/last_response.json", "w", encoding="utf-8") as f:
            json.dump(resp, f, indent=2)
        show(question, summarize(resp))