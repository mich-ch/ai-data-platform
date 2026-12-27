"""Ask Cortex Analyst a question in plain English about the HCP data.

    python -m ai.ask_analyst "How many doctors are there per data quality status?"

Analyst reads the semantic view, writes the SQL, and this script runs that SQL and prints the rows.
"""
import os
import sys

import requests

from ingestion.snowflake_conn import get_connection

# 1) The semantic view Analyst must use (built in semantic/hcp_analytics.sql)
SEMANTIC_VIEW = "ACADEMY_DB.SEMANTIC.HCP_ANALYTICS"
# 2) Analyst's address: your account's Snowflake URL + the Analyst API path
URL = f"https://{os.environ['SNOWFLAKE_ACCOUNT']}.snowflakecomputing.com/api/v2/cortex/analyst/message"


def ask(question: str) -> None:
    # 3) Log in as the dbt robot user (TRANSFORMER_ROLE owns the semantic view)
    with get_connection(role="TRANSFORMER_ROLE", warehouse="AI_WH",
                        user=os.environ["SNOWFLAKE_TRANSFORM_USER"],
                        key_path=os.environ["SNOWFLAKE_TRANSFORM_KEY_PATH"]) as conn:
        # 4) Send the question. The session token from our login proves who we are.
        body = {
            "messages": [{"role": "user", "content": [{"type": "text", "text": question}]}],
            "semantic_view": SEMANTIC_VIEW,
        }
        headers = {"Authorization": f'Snowflake Token="{conn.rest.token}"',
                   "Content-Type": "application/json", "Accept": "application/json"}
        resp = requests.post(URL, json=body, headers=headers, timeout=120)
        if resp.status_code != 200:
            raise SystemExit(f"Analyst error {resp.status_code}: {resp.text[:500]}")

        # 5) The answer is a list of pieces: text (explanation), sql (the query), or suggestions
        sql = None
        for part in resp.json()["message"]["content"]:
            if part["type"] == "text":
                print(f"\nAnalyst says: {part['text']}")
            elif part["type"] == "sql":
                sql = part["statement"]
                print(f"\nSQL it wrote:\n{sql}")
            elif part["type"] in ("suggestion", "suggestions"):
                print("\nQuestion unclear. Try one of:", *part.get("suggestions", []), sep="\n  - ")

        # 6) Run the SQL ourselves and print the result
        if sql:
            cur = conn.cursor()
            cur.execute(sql)
            print("\nResult:")
            print("  " + " | ".join(c[0] for c in cur.description))
            for row in cur.fetchmany(20):
                print("  " + " | ".join(str(v) for v in row))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python -m ai.ask_analyst "your question"')
    ask(" ".join(sys.argv[1:]))