"""Streamlit dispatch console for the cold-chain FDE agent.

Run from the project root:  streamlit run src/ui.py
"""
import hmac
import json
import os
import sys
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st
from langchain_core.messages import HumanMessage, ToolMessage
from sqlalchemy import text

# ==========================================
# 1. PATHS & IMPORTS
# ==========================================
script_dir = Path(__file__).resolve().parent
project_root = script_dir.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from Scripts.db import admin_engine, agent_engine  # noqa: E402  (also loads .env)
from src.orchestrator import fde_agent  # noqa: E402


@st.cache_resource(show_spinner=False)
def get_log_engine():
    """Agent-credential engine: may only INSERT into AUDIT.AgentAuditLog."""
    return agent_engine()


def write_audit_log(session_id: str, node_name: str, tool_name: str, content: str) -> None:
    """Append an execution trace to the audit table; never interrupt the UI on failure."""
    try:
        with get_log_engine().begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO AUDIT.AgentAuditLog (SessionID, NodeExecuted, ToolName, Content)
                    VALUES (:session_id, :node_name, :tool_name, :content)
                """),
                {"session_id": session_id, "node_name": node_name,
                 "tool_name": tool_name, "content": content},
            )
    except Exception as e:
        print(f"Audit log failed (silent): {e}")


# ==========================================
# 2. PAGE CONFIG & THEME
# ==========================================
st.set_page_config(
    page_title="Cold-Chain Dispatch Console",
    page_icon="🧊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .stApp { background-color: #0B0E14; color: #E2E8F0; }
    div[data-testid="stSidebar"] { background-color: #111622; border-right: 1px solid #1E293B; }
    .stMarkdown code { background-color: #1E293B !important; color: #38BDF8 !important; }
</style>
""", unsafe_allow_html=True)

# ==========================================
# 3. SESSION STATE
# ==========================================
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())
if "ui_messages" not in st.session_state:
    st.session_state.ui_messages = []

thread_config = {"configurable": {"thread_id": st.session_state.thread_id}}

# ==========================================
# 4. SIDEBAR
# ==========================================
with st.sidebar:
    st.title("🧊 FDE Command Center")
    app_mode = st.radio("System Mode", ["🧊 Dispatch Console", "🛡️ Security & Audit Logs"])

    st.markdown("---")
    st.caption(f"Session: `{st.session_state.thread_id[:8]}...`")
    st.markdown(f"**Reasoning LLM:** `{os.getenv('Agent_llm', 'OLLAMA').upper()}`")
    st.markdown(f"**Embeddings:** `{os.getenv('Embeddings_model', 'LOCAL').upper()}`")

    st.markdown("---")
    if st.button("🗑️ New Session", width="stretch"):
        st.session_state.ui_messages = []
        st.session_state.thread_id = str(uuid.uuid4())
        st.rerun()


EXAMPLE_QUESTIONS = [
    "How many shipments are High Risk, and what does the SOP say to do for a temperature excursion?",
    "Show the 5 hottest cold-chain breaches and the current weather at those locations.",
    "How many High Risk shipments need Tier 2 escalation? Show the 5 with the highest delay probability.",
    "How many shipments face port congestion above 7, and what diversion does the SOP require?",
    "Compare average cargo temperature and delay probability across risk classes.",
]

BREACH_TEMP_C = 4.0        # SOP §1: fresh perishables must stay between 0.0 and 4.0 °C
CONGESTION_LIMIT = 7.0     # SOP §2: standard routing suspended above this port congestion
ESCALATION_DELAY = 0.65    # SOP §3: High Risk + delay probability above this -> Tier 2


@st.cache_data(ttl="1h", show_spinner=False)
def load_fleet_metrics() -> dict:
    """Fleet-wide aggregates from the semantic view, read with the read-only agent login."""
    with get_log_engine().connect() as conn:
        summary = conn.execute(text("""
            SELECT
                COUNT(*)                                                         AS total,
                SUM(CASE WHEN Risk_Classification = 'High Risk' THEN 1 ELSE 0 END) AS high_risk,
                SUM(CASE WHEN Current_Temperature_C > :breach THEN 1 ELSE 0 END)  AS breaches,
                AVG(CAST(Delay_Probability AS FLOAT))                            AS avg_delay,
                SUM(CASE WHEN Port_Congestion_Level > :congestion THEN 1 ELSE 0 END) AS congested,
                SUM(CASE WHEN Risk_Classification = 'High Risk'
                          AND Delay_Probability > :escalation THEN 1 ELSE 0 END)  AS escalations,
                MIN([Timestamp]) AS first_ts,
                MAX([Timestamp]) AS last_ts
            FROM FDE_VIEWS.VW_ACTIVE_FLEET
        """), {"breach": BREACH_TEMP_C, "congestion": CONGESTION_LIMIT,
               "escalation": ESCALATION_DELAY}).mappings().one()

        risk_mix = pd.read_sql(text("""
            SELECT Risk_Classification AS risk_class, COUNT(*) AS shipments
            FROM FDE_VIEWS.VW_ACTIVE_FLEET
            GROUP BY Risk_Classification
        """), conn)

        monthly = pd.read_sql(text("""
            SELECT DATEFROMPARTS(YEAR([Timestamp]), MONTH([Timestamp]), 1) AS month,
                   100.0 * SUM(CASE WHEN Current_Temperature_C > :breach THEN 1 ELSE 0 END)
                         / COUNT(*) AS breach_rate_pct
            FROM FDE_VIEWS.VW_ACTIVE_FLEET
            GROUP BY DATEFROMPARTS(YEAR([Timestamp]), MONTH([Timestamp]), 1)
            ORDER BY month
        """), conn, params={"breach": BREACH_TEMP_C})

    return {"summary": dict(summary), "risk_mix": risk_mix, "monthly": monthly}


@st.fragment
def fleet_metrics_section() -> None:
    """KPI cards + charts. A fragment, so a slow (resuming) database never blocks the chat."""
    with st.skeleton(height=330):
        try:
            data = load_fleet_metrics()
        except Exception as e:
            st.warning(f"Fleet metrics are unavailable right now ({type(e).__name__}). "
                       "The database may be resuming; try again in a minute.",
                       icon=":material/cloud_off:")
            if st.button("Retry", icon=":material/refresh:", key="retry_metrics"):
                load_fleet_metrics.clear()
                st.rerun(scope="fragment")
            return

        s = data["summary"]
        total = s["total"] or 0
        pct = (lambda n: f"{100 * (n or 0) / total:.1f}% of fleet") if total else (lambda n: "")
        st.caption(f"{total:,} telemetry records, {s['first_ts']:%b %Y} to {s['last_ts']:%b %Y}. "
                   "Thresholds follow the cold-chain SOP. Refreshed hourly.")

        with st.container(horizontal=True):
            st.metric("Shipments tracked", f"{total:,}", border=True,
                      icon=":material/local_shipping:")
            st.metric("High risk", f"{s['high_risk'] or 0:,}", pct(s["high_risk"]),
                      delta_color="off", delta_arrow="off", border=True,
                      icon=":material/warning:")
            st.metric("Cold-chain breaches", f"{s['breaches'] or 0:,}", pct(s["breaches"]),
                      delta_color="off", delta_arrow="off", border=True,
                      icon=":material/thermostat:",
                      help=f"Cargo temperature above {BREACH_TEMP_C} °C (SOP §1).",
                      chart_data=data["monthly"]["breach_rate_pct"].tolist(), chart_type="line")
            st.metric("Tier 2 escalations", f"{s['escalations'] or 0:,}", pct(s["escalations"]),
                      delta_color="off", delta_arrow="off", border=True,
                      icon=":material/priority_high:",
                      help=f"High Risk with delay probability above {ESCALATION_DELAY} (SOP §3).")
            st.metric("Port congestion > 7", f"{s['congested'] or 0:,}", pct(s["congested"]),
                      delta_color="off", delta_arrow="off", border=True,
                      icon=":material/directions_boat:",
                      help=f"Port congestion level above {CONGESTION_LIMIT} (SOP §2).")
            st.metric("Avg delay probability", f"{(s['avg_delay'] or 0):.0%}", border=True,
                      icon=":material/schedule:")

        col1, col2 = st.columns([1, 2])
        with col1:
            with st.container(border=True):
                st.markdown("**Shipments by risk class**")
                st.bar_chart(data["risk_mix"], x="risk_class", y="shipments",
                             x_label="", y_label="Shipments", height=220)
        with col2:
            with st.container(border=True):
                st.markdown("**Monthly cold-chain breach rate (%)**")
                st.line_chart(data["monthly"], x="month", y="breach_rate_pct",
                              x_label="", y_label="Breach rate (%)", height=220)


def ask_example(question: str) -> None:
    st.session_state.pending_prompt = question


def render_about_panel() -> None:
    """Expandable intro: what the project is, what to ask, and live fleet metrics."""
    with st.expander("About this project", icon=":material/info:",
                     expanded=not st.session_state.ui_messages):
        st.markdown(
            "An AI dispatch assistant for a refrigerated (cold-chain) fleet. Ask a question in "
            "plain English. The agent decides which tools to use and answers with an executive "
            "summary, a telemetry table and an action plan that cites the company SOP."
        )
        with st.container(horizontal=True):
            for icon, title, body in [
                (":material/database:", "Fleet telemetry",
                 "Read-only T-SQL over 32k shipment records: GPS, cargo temperature, risk "
                 "class, delay probability and port congestion."),
                (":material/partly_cloudy_day:", "Live corridor conditions",
                 "Current weather and wind at any shipment's coordinates (Open-Meteo)."),
                (":material/menu_book:", "SOP compliance",
                 "Semantic search over the cold-chain policy (Pinecone vector index)."),
            ]:
                with st.container(border=True):
                    st.markdown(f"{icon} **{title}**")
                    st.caption(body)
        st.caption("Reasoning: LangGraph agent on DeepSeek. Every tool call is written to an "
                   "append-only audit log. The database login can only read one view.")

        st.markdown("**Try a question**")
        with st.container(horizontal=True, wrap=True):
            for i, question in enumerate(EXAMPLE_QUESTIONS):
                st.button(question, key=f"example_{i}", icon=":material/chat:",
                          on_click=ask_example, args=(question,))

        st.markdown("**Fleet at a glance**")
        fleet_metrics_section()


def render_traces(traces: list[dict]) -> None:
    for trace in traces:
        if trace["type"] == "tool_input":
            st.markdown(f"**⚡ Tool called:** `{trace['name']}`")
            with st.expander(f"📥 Input ({trace['name']})", expanded=False):
                st.json(trace["args"])
        elif trace["type"] == "tool_output":
            with st.expander(f"📤 Output ({trace['name']})", expanded=False):
                st.code(trace["content"], language="text")


# ==========================================
# 5. DISPATCH CONSOLE
# ==========================================
if app_mode == "🧊 Dispatch Console":
    st.title("Cold-Chain Incident Control Dashboard")
    st.caption("Fleet telemetry • Live corridor conditions • SOP compliance")

    render_about_panel()

    for entry in st.session_state.ui_messages:
        with st.chat_message(entry["role"], avatar="👤" if entry["role"] == "user" else "🤖"):
            render_traces(entry.get("traces", []))
            st.markdown(entry["content"])

    typed = st.chat_input("Ask about fleet telemetry, corridor conditions, or SOP thresholds...")
    if user_input := typed or st.session_state.pop("pending_prompt", None):
        st.session_state.ui_messages.append({"role": "user", "content": user_input})
        with st.chat_message("user", avatar="👤"):
            st.markdown(user_input)

        with st.chat_message("assistant", avatar="🤖"):
            final_response = ""
            traces: list[dict] = []
            sid = st.session_state.thread_id

            with st.status("🧠 Reasoning...", expanded=True) as status:
                try:
                    events = fde_agent.stream(
                        {"messages": [HumanMessage(content=user_input)]},
                        config=thread_config,
                        stream_mode="updates",
                    )
                    for event in events:
                        for node_name, node_state in event.items():
                            if node_name == "reasoner":
                                msg = node_state["messages"][-1]
                                for call in getattr(msg, "tool_calls", None) or []:
                                    status.update(label=f"🧠 Calling {call['name']}...")
                                    trace = {"type": "tool_input", "name": call["name"], "args": call["args"]}
                                    render_traces([trace])
                                    traces.append(trace)
                                    write_audit_log(sid, "reasoner", call["name"], json.dumps(call["args"]))
                                if msg.content and not getattr(msg, "tool_calls", None):
                                    final_response = msg.content
                                    status.update(label="📝 Writing response...")
                                    write_audit_log(sid, "reasoner_final", "LLM Text Synthesis", final_response)

                            elif node_name == "tools":
                                status.update(label="🔧 Running tools...")
                                for msg in node_state.get("messages", []):
                                    if isinstance(msg, ToolMessage):
                                        trace = {"type": "tool_output", "name": msg.name, "content": msg.content}
                                        render_traces([trace])
                                        traces.append(trace)
                                        write_audit_log(sid, "tools", msg.name, msg.content)

                    status.update(label="Done", state="complete", expanded=False)
                except Exception as e:
                    status.update(label="Failed", state="error", expanded=True)
                    st.error(f"Agent error: {e}")

            if final_response:
                st.markdown(final_response)
                st.session_state.ui_messages.append(
                    {"role": "assistant", "content": final_response, "traces": traces}
                )
            else:
                st.warning("⚠️ The agent finished without a final answer. Try rephrasing the question.")

# ==========================================
# 6. AUDIT LOG VIEWER (admin only)
# ==========================================
elif app_mode == "🛡️ Security & Audit Logs":
    st.title("🛡️ Agent Audit Trail")
    st.caption("Admin view of AUDIT.AgentAuditLog. The agent login can write here but cannot read.")

    with st.form("admin_auth_form"):
        col1, col2 = st.columns(2)
        with col1:
            input_user = st.text_input("Admin Username", value=os.getenv("SQL_ADMIN_USER", ""))
        with col2:
            input_pass = st.text_input("Admin Password", type="password")
        submitted = st.form_submit_button("Authenticate & Load Logs", width="stretch")

    if submitted:
        expected_user = os.getenv("SQL_ADMIN_USER", "")
        expected_pass = os.getenv("SQL_ADMIN_PASSWORD", "")
        valid = bool(expected_pass) and hmac.compare_digest(input_user, expected_user) \
            and hmac.compare_digest(input_pass, expected_pass)

        if not valid:
            st.error("❌ Invalid administrator credentials.")
        else:
            try:
                with admin_engine().connect() as conn:
                    df = pd.read_sql(text("""
                        SELECT TOP 1000 LogID, [Timestamp], SessionID, NodeExecuted, ToolName, Content
                        FROM AUDIT.AgentAuditLog
                        ORDER BY [Timestamp] DESC
                    """), conn)
                st.success("✅ Authenticated as admin.")
                if df.empty:
                    st.info("No audit logs yet. Run a query in the Dispatch Console first.")
                else:
                    st.dataframe(
                        df,
                        column_config={
                            "LogID": st.column_config.NumberColumn("ID", format="%d"),
                            "Timestamp": st.column_config.DatetimeColumn("Time (UTC)", format="DD/MM/YYYY h:mm a"),
                            "SessionID": "Session",
                            "NodeExecuted": "Graph Node",
                            "ToolName": "Tool",
                            "Content": "Payload",
                        },
                        hide_index=True,
                        width="stretch",
                        height=600,
                    )
            except Exception as e:
                st.error(f"Database query failed: {e}")
