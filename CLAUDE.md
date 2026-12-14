# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Cold-chain logistics AI assistant, modeled on github.com/nimowhyca/cold-chain-logistics-FDE-Project. Python 3.12, deps in `requirements.txt`, venv at `.venv`.

## Local database

SQL Server 2022 in Docker (`docker-compose.yml`, container `logistics-mssql`, port 1433). Config lives in `.env` (template: `.env.example`). Requires Microsoft ODBC Driver 18 (`brew install msodbcsql18`).

- Full setup (start container, ingest CSV, create view and read-only login): `./Scripts/setup_db.sh`
- `SQL_PLATFORM` in `.env` selects `LOCAL` (Docker, unencrypted) or `AZURE` (Azure SQL Database: encrypted, no database creation, contained agent user). Both use the same scripts.
- `Scripts/ingest_legacy_data.py` loads `Data/Raw/*.csv` into `LogisticsDB.dbo.TBL_SC_FLEET_HIST_RAW` using deliberately messy legacy column names.
- `Scripts/setup_security_and_view.sql` exposes clean column names via `FDE_VIEWS.VW_ACTIVE_FLEET` and creates the agent principal (`SQL_AGENT_USER`), which can only SELECT from that view. Apply it with `python Scripts/apply_sql_setup.py`, not sqlcmd. It must stay free of `USE` statements so it also runs on Azure SQL.
- `Scripts/db.py` provides `admin_engine()` (ingestion only) and `agent_engine()` (what agent tools must use, `src/agent_tools.py` included). Queries are T-SQL.
- Re-run ingestion alone with `python Scripts/ingest_legacy_data.py` from the repo root. Scripts import `db` as a sibling module. The table is rebuilt each time (`if_exists="replace"`).
- When adding or renaming a column, update `LEGACY_MAPPING` in the ingest script and the view in the SQL file together. The agent login is explicitly denied the raw table.
- On Apple Silicon, the image runs under amd64 emulation, so enable Rosetta in Docker Desktop.

The agent layer is not written yet. `requirements.txt` pins the planned stack: LangGraph, LangChain with OpenAI, Pinecone or FAISS, and Streamlit. There are no tests or lint config yet.

## Agent and UI

- `src/agent_tools.py`: three LangChain tools (SQL view query, Open-Meteo weather, Pinecone SOP search). Embedding model and index chosen by `Embeddings_model`.
- `src/orchestrator.py`: LangGraph graph `fde_agent` (reasoner ↔ ToolNode, MemorySaver). LLM chosen by `Agent_llm`. The system prompt in `src/prompts/system_prompt.txt` is prepended inside `reasoning_node`, not stored in state. `python src/orchestrator.py` gives a terminal chat.
- `src/ui.py`: Streamlit console (`streamlit run src/ui.py`). Writes every tool call and answer to `AUDIT.AgentAuditLog` with the agent login (INSERT only); the audit page reads it with the admin login.
- Quick UI smoke test: `streamlit.testing.v1.AppTest.from_file("src/ui.py").run()`.

## Deployment

Production runs as the Streamlit app on an Oracle Cloud VM (currently x86; the image also builds for Ampere A1 arm64), with Azure SQL Database for data and Cloudflare in front, at `www.hemantaryapanwar.com/logistics`. Files: `Dockerfile`, `deploy/docker-compose.oracle.yml` (app + cloudflared, no published ports), `deploy/deploy_oracle.sh` (run locally), `deploy/oracle_bootstrap.sh` (runs on the VM), and `deploy/cloudflare-worker/` (path route). See `deploy/README.md`. Streamlit's base path comes from `STREAMLIT_SERVER_BASE_URL_PATH`. At container start, `Scripts/warmup_app.py` opens one session against the local server, so the agent and embedding model load before the first visitor. The Worker rewrites `Origin` and redirect `Location` headers, because Streamlit rejects cross-origin WebSockets and builds redirects from the tunnel host.
