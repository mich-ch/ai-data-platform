"""HCP Data Steward app: one screen for the whole platform.

    streamlit run apps/streamlit_app.py

Tab 1 Ask:              chat with the Cortex Agent (Day 11), and see how it answered.
Tab 2 Data quality:     DQ status from the semantic view (Day 10) and rule results from DQ_RESULTS (Day 7).
Tab 3 Pipeline health:  last pipeline runs from PIPELINE_HEALTH (Day 8): status, failed step, where, why, impact.
"""
import sys
from pathlib import Path

# 1) Streamlit starts in the apps folder. Add the repo folder, so "from ai..." and "from ingestion..." work.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from ai.ask_agent import connect, run_agent, summarize

st.set_page_config(page_title="HCP Data Steward", page_icon="🩺", layout="wide")


# 2) ONE Snowflake connection for the whole app (cache_resource = create once, reuse on every click)
@st.cache_resource
def get_conn():
    return connect()


# 3) Run a query and return a table. cache_data = remember the result for 5 minutes,
#    so clicking around doesn't re-run every query (faster, and cheaper on the warehouse).
@st.cache_data(ttl=300)
def query(sql: str, params: tuple | None = None) -> pd.DataFrame:
    cur = get_conn().cursor()
    cur.execute(sql, params)
    df = cur.fetch_pandas_all()
    df.columns = [c.lower() for c in df.columns]
    return df


# 4) Sidebar: what this app is, and a button to fetch fresh data
with st.sidebar:
    st.title("🩺 HCP Data Steward")
    st.caption("Snowflake · dbt · Airflow · Cortex Agent")
    st.write("Logged in as **SVC_TRANSFORM** with role **TRANSFORMER_ROLE**. "
             "You only see what this role can see.")
    if st.button("🔄 Refresh data"):
        st.cache_data.clear()
        st.rerun()

tab_ask, tab_dq, tab_health, tab_lineage = st.tabs(["💬 Ask", "✅ Data quality", "🚦 Pipeline health", "🧬 Lineage"])


# ---------------------------------------------------------------- Tab 1: Ask the agent
with tab_ask:
    st.subheader("Ask about doctors, data quality or the stewardship policies")
    st.caption("Each question is answered on its own: the agent does not remember earlier questions.")

    # 5) The chat history lives in session_state: it survives Streamlit's re-run on every click
    if "chat" not in st.session_state:
        st.session_state.chat = []

    # 6) Sample questions as buttons (the same ones as in the agent's definition)
    samples = ["How many doctors are blocked, and what are we allowed to do with them?",
               "How many cardiologists do we have in Greece?",
               "What must a steward do with a record that has licence TBD?"]
    clicked = None
    for col, sample in zip(st.columns(len(samples)), samples):
        if col.button(sample, width="stretch"):
            clicked = sample

    # 7) Show the earlier questions and answers
    def show_details(s: dict) -> None:
        with st.expander(f"How I answered · tools: {', '.join(s['tools']) or 'none'}"):
            for sql in s["sql"]:
                st.code(sql, language="sql")
            for p in s["passages"][:4]:
                st.markdown(f"- 📄 {p}")
            for w in s["warnings"]:
                st.warning(w)

    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["text"])
            if msg.get("details"):
                show_details(msg["details"])

    # 8) A new question: typed in the box, or a sample button
    question = st.chat_input("Type your question") or clicked
    if question:
        st.session_state.chat.append({"role": "user", "text": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("The agent is planning and calling its tools (10–30 seconds)..."):
                try:
                    s = summarize(run_agent(get_conn(), question))
                    text = s["answer"] or "_The agent returned no text. Open the details below._"
                except Exception as e:  # show the error in the app instead of crashing it
                    s, text = None, f"⚠️ The agent call failed: {e}"
            st.markdown(text)
            if s:
                show_details(s)
        st.session_state.chat.append({"role": "assistant", "text": text, "details": s})


# ---------------------------------------------------------------- Tab 2: Data quality
with tab_dq:
    st.subheader("Data quality of the HCP master")

    # 9) Status counts come from the SEMANTIC VIEW: the same metric the AI uses (one version of the truth)
    status = query("SELECT dq_status, AGG(doctor_count) AS doctors "
                   "FROM ACADEMY_DB.SEMANTIC.HCP_ANALYTICS GROUP BY dq_status")
    counts = dict(zip(status["dq_status"], status["doctors"]))
    total = int(sum(counts.values()))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Doctors", f"{total:,}")
    c2.metric("OK", f"{int(counts.get('OK', 0)):,}")
    c3.metric("WARNING", f"{int(counts.get('WARNING', 0)):,}")
    blocked = int(counts.get("BLOCKED", 0))
    c4.metric("BLOCKED", f"{blocked:,}", f"{100 * blocked / total:.1f}% of doctors" if total else None,
              delta_color="off")

    # 10) The latest result of every DQ rule (the last snapshot in DQ_RESULTS)
    rules = query("""
        SELECT rule_id, severity, failed_rows, total_rows, pass_pct, checked_at
        FROM ACADEMY_DB.DQ.DQ_RESULTS
        QUALIFY checked_at = MAX(checked_at) OVER ()
        ORDER BY failed_rows DESC""")
    left, right = st.columns(2)
    with left:
        st.markdown("**Failed rows per rule (latest check)**")
        st.bar_chart(rules, x="rule_id", y="failed_rows", color="severity", horizontal=True)
    with right:
        st.markdown("**Blocked doctors per specialty (top 8)**")
        spec = query("SELECT specialty, AGG(blocked_doctor_count) AS blocked "
                     "FROM ACADEMY_DB.SEMANTIC.HCP_ANALYTICS GROUP BY specialty "
                     "ORDER BY blocked DESC NULLS LAST LIMIT 8")
        st.bar_chart(spec, x="specialty", y="blocked", horizontal=True)
    st.dataframe(rules, hide_index=True, width="stretch")

    # 11) History: is quality getting better or worse? One line per rule, one point per check.
    st.markdown("**Failed rows over time**")
    trend = query("SELECT checked_at, rule_id, failed_rows FROM ACADEMY_DB.DQ.DQ_RESULTS ORDER BY checked_at")
    st.line_chart(trend, x="checked_at", y="failed_rows", color="rule_id")


# ---------------------------------------------------------------- Tab 3: Pipeline health
with tab_health:
    st.subheader("Pipeline runs (Airflow → ingestion → dbt → DQ)")

    # 12) The last 20 runs from the PIPELINE_HEALTH view
    runs = query("""
        SELECT pipeline_run_id, started_at, finished_at, pipeline_status, failed_step, failed_where,
               error_message, rows_loaded, ingest_retries, dbt_nodes, dbt_failed, dbt_skipped
        FROM ACADEMY_DB.DQ.PIPELINE_HEALTH
        ORDER BY started_at DESC
        LIMIT 20""")
    if runs.empty:
        st.info("No pipeline runs yet. Trigger the hcp_pipeline DAG in Airflow.")
        st.stop()

    last = runs.iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Last run", last["pipeline_status"])
    c2.metric("Runs OK (last 20)", int((runs["pipeline_status"] == "OK").sum()))
    c3.metric("Runs FAILED or INCOMPLETE", int(runs["pipeline_status"].isin(["FAILED", "INCOMPLETE"]).sum()))

    # 13) Colour the status column: green / orange / red
    colours = {"OK": "#c8f0d8", "WARNING": "#ffe8a3", "FAILED": "#ffc9c9", "INCOMPLETE": "#ffc9c9"}
    st.dataframe(runs.drop(columns=["error_message"]).style.map(
                     lambda v: f"background-color: {colours.get(v, '')}", subset=["pipeline_status"]),
                 hide_index=True, width="stretch")

    # 14) Drill into one run: what failed, where, why, and what it affected
    run_id = st.selectbox("Look at one run", runs["pipeline_run_id"])
    run = runs[runs["pipeline_run_id"] == run_id].iloc[0]
    if run["pipeline_status"] in ("FAILED", "INCOMPLETE"):
        st.error(f"**{run['pipeline_status']}** in step **{run['failed_step']}** at **{run['failed_where'] or '?'}**\n\n"
                 f"{run['error_message'] or ''}")
    else:
        st.success(f"**{run['pipeline_status']}**: {int(run['dbt_nodes'] or 0)} dbt nodes, "
                   f"{int(run['rows_loaded'] or 0)} rows loaded")

    left, right = st.columns(2)
    with left:
        st.markdown("**Ingestion, per source**")
        st.dataframe(query("""
            SELECT source, status, rows_loaded, started_at, error_message
            FROM ACADEMY_DB.RAW.INGEST_LOG
            WHERE pipeline_run_id = %s
            ORDER BY started_at""", (run_id,)), hide_index=True, width="stretch")
    with right:
        # 15) Impact: models and tests that did not run because something upstream failed
        st.markdown("**Affected: skipped because of the failure**")
        skipped = query("""
            SELECT resource_type, node_name
            FROM (SELECT * FROM ACADEMY_DB.DQ.DBT_RUN_RESULTS
                  WHERE pipeline_run_id = %s
                  QUALIFY ROW_NUMBER() OVER (PARTITION BY node_name ORDER BY logged_at DESC) = 1)
            WHERE status = 'skipped'
            ORDER BY resource_type, node_name""", (run_id,))
        if skipped.empty:
            st.write("Nothing was skipped.")
        else:
            st.dataframe(skipped, hide_index=True, width="stretch")


    # ---------------------------------------------------------------- Tab 4: Lineage (Day 12, step C8)
# 16) Lineage straight from Snowflake: SNOWFLAKE.CORE.GET_LINEAGE. Snowflake records which object's data
#     went into which (CREATE VIEW, CREATE TABLE AS SELECT, INSERT, MERGE, COPY INTO, semantic views, agents).
#     Each call starts at one object and walks up to 5 steps UPSTREAM (where it came from) or DOWNSTREAM (where it goes).
LINEAGE_STARTS = [
    ("ACADEMY_DB.DQ.PIPELINE_HEALTH", "TABLE", "UPSTREAM"),             # the end of the dbt chain
    ("ACADEMY_DB.AI.HCP_STEWARD_AGENT", "CORTEX_AGENT", "UPSTREAM"),     # the end of the AI chain
    ("ACADEMY_DB.RAW.HCP_PROFILES", "TABLE", "DOWNSTREAM"),              # everything built from RAW
    ("ACADEMY_DB.RAW.HCO_PROFILES", "TABLE", "DOWNSTREAM"),
]
SCHEMAS = ["RAW", "STAGING", "CURATED", "DQ", "SEMANTIC", "AI"]          # left to right
STATUS_COLOUR = {"success": "#c8f0d8", "error": "#ffc9c9", "skipped": "#e0e0e0"}
SHAPE = {"SEMANTIC_VIEW": "hexagon", "CORTEX_SEARCH_SERVICE": "ellipse", "CORTEX_AGENT": "doubleoctagon",
         "STAGE": "folder"}


# 17) Ask Snowflake for the edges (one row = one arrow), from every start point, and keep each arrow once
@st.cache_data(ttl=600)
def load_lineage() -> tuple[pd.DataFrame, list[str]]:
    frames, problems = [], []
    for name, domain, direction in LINEAGE_STARTS:
        try:
            frames.append(query(
                "SELECT source_object_database, source_object_schema, source_object_name, source_object_domain, "
                "target_object_database, target_object_schema, target_object_name, target_object_domain, distance "
                "FROM TABLE(SNOWFLAKE.CORE.GET_LINEAGE(%s, %s, %s, 5))", (name, domain, direction)))
        except Exception as e:  # e.g. the object doesn't exist yet: skip it, show why
            problems.append(f"{name}: {str(e)[:150]}")
    if not frames:
        return pd.DataFrame(), problems
    edges = pd.concat(frames, ignore_index=True)
    # Objects your role may not see come back as '***': leave them out of the picture
    edges = edges[(edges["source_object_name"] != "***") & (edges["target_object_name"] != "***")]
    return edges.drop_duplicates(subset=["source_object_schema", "source_object_name",
                                         "target_object_schema", "target_object_name"]), problems


# 18) Turn the edges into nodes: "SCHEMA.NAME" -> {schema, name, domain, parents}
def build_nodes(edges: pd.DataFrame) -> dict:
    nodes = {}
    for side in ("source", "target"):
        for _, r in edges.iterrows():
            key = f"{r[f'{side}_object_schema']}.{r[f'{side}_object_name']}"
            nodes.setdefault(key, {"schema": r[f"{side}_object_schema"], "name": r[f"{side}_object_name"],
                                   "domain": r[f"{side}_object_domain"], "parents": set()})
    for _, r in edges.iterrows():
        nodes[f"{r['target_object_schema']}.{r['target_object_name']}"]["parents"].add(
            f"{r['source_object_schema']}.{r['source_object_name']}")
    return nodes


# 19) Impact: everything downstream of one object (its children, their children, ...)
def downstream(nodes: dict, start: str) -> set:
    found, todo = set(), [start]
    while todo:
        current = todo.pop()
        for key, n in nodes.items():
            if current in n["parents"] and key not in found:
                found.add(key)
                todo.append(key)
    return found


# 20) The picture in DOT (the text language of Graphviz): one frame per schema, one box per object
def to_dot(nodes: dict, status: dict, impacted: set, focus: str | None) -> str:
    lines = ['digraph { rankdir=LR; node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];']
    for schema in SCHEMAS + sorted({n["schema"] for n in nodes.values()} - set(SCHEMAS)):
        members = [k for k, n in nodes.items() if n["schema"] == schema]
        if not members:
            continue
        lines.append(f'subgraph "cluster_{schema}" {{ label="{schema}"; color="#bbbbbb";')
        for key in members:
            n = nodes[key]
            fill = STATUS_COLOUR.get(status.get(n["name"].lower()), "white")
            shape = f', shape={SHAPE[n["domain"]]}' if n["domain"] in SHAPE else ""
            border = ', color="#d62728", penwidth=3' if key in impacted or key == focus else ""
            lines.append(f'"{key}" [label="{n["name"].lower()}", fillcolor="{fill}"{shape}{border}];')
        lines.append("}")
    for key, n in nodes.items():
        for parent in sorted(n["parents"]):
            lines.append(f'"{parent}" -> "{key}";')
    lines.append("}")
    return "\n".join(lines)


with tab_lineage:
    st.subheader("Lineage: which object feeds which (recorded by Snowflake)")
    edges, problems = load_lineage()
    for p in problems:
        st.warning(f"No lineage from {p}")
    if edges.empty:
        st.info("Snowflake returned no lineage yet. See the Fix table in the guide (step C8).")
        st.stop()
    nodes = build_nodes(edges)

    # 21) Colour by what dbt did in one pipeline run: green = built, red = failed, grey = skipped
    run_ids = query("SELECT pipeline_run_id FROM ACADEMY_DB.DQ.PIPELINE_HEALTH ORDER BY started_at DESC LIMIT 20")
    left, right = st.columns(2)
    run_id = left.selectbox("Colour by pipeline run", run_ids["pipeline_run_id"], key="lineage_run")
    focus = right.selectbox("Show the impact of a change to", ["(none)"] + sorted(nodes),
                            format_func=lambda k: k if k == "(none)" else k.lower())
    focus = None if focus == "(none)" else focus

    status = {}
    if run_id:
        last = query("""
            SELECT node_name, status
            FROM ACADEMY_DB.DQ.DBT_RUN_RESULTS
            WHERE pipeline_run_id = %s AND resource_type IN ('model', 'seed')
            QUALIFY ROW_NUMBER() OVER (PARTITION BY node_name ORDER BY logged_at DESC) = 1""", (run_id,))
        status = {name.lower(): s for name, s in zip(last["node_name"], last["status"])}
    impacted = downstream(nodes, focus) if focus else set()

    # 22) Streamlit draws DOT text by itself (no Graphviz install needed)
    st.graphviz_chart(to_dot(nodes, status, impacted, focus), width="stretch")
    st.caption("🟩 built · 🟥 failed · ⬜ skipped · white = not built by dbt in this run · red border = affected by the change · "
               "hexagon = semantic view · ellipse = search service · double octagon = agent")
    if focus:
        st.markdown(f"**Changing `{focus.lower()}` affects {len(impacted)} downstream object(s):** "
                    + (", ".join(f"`{k.lower()}`" for k in sorted(impacted)) or "none"))
    with st.expander(f"The {len(edges)} arrows as a table"):
        st.dataframe(edges, hide_index=True, width="stretch")