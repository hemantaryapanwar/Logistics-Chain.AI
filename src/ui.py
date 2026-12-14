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
    if st.button("🗑️ New Session", use_container_width=True):
        st.session_state.ui_messages = []
        st.session_state.thread_id = str(uuid.uuid4())
        st.rerun()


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

    for entry in st.session_state.ui_messages:
        with st.chat_message(entry["role"], avatar="👤" if entry["role"] == "user" else "🤖"):
            render_traces(entry.get("traces", []))
            st.markdown(entry["content"])

    if user_input := st.chat_input("Ask about fleet telemetry, corridor conditions, or SOP thresholds..."):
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
        submitted = st.form_submit_button("Authenticate & Load Logs", use_container_width=True)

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
                        use_container_width=True,
                        height=600,
                    )
            except Exception as e:
                st.error(f"Database query failed: {e}")
