# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Cold-chain logistics AI assistant, modeled on github.com/nimowhyca/cold-chain-logistics-FDE-Project. Python 3.12, deps in `requirements.txt`, venv at `.venv`.

## Local database

SQL Server 2022 in Docker (`docker-compose.yml`, container `logistics-mssql`, port 1433). Config lives in `.env` (template: `.env.example`). Requires Microsoft ODBC Driver 18 (`brew install msodbcsql18`).

- Full setup (start container, ingest CSV, create view and read-only login): `./Scripts/setup_db.sh`
- `Scripts/ingest_legacy_data.py` loads `Data/Raw/*.csv` into `LogisticsDB.dbo.TBL_SC_FLEET_HIST_RAW` using deliberately messy legacy column names.
- `Scripts/setup_security_and_view.sql` exposes clean column names via `FDE_VIEWS.VW_ACTIVE_FLEET` and creates the agent login (`SQL_AGENT_USER`), which can only SELECT from that view.
- `Scripts/db.py` provides `admin_engine()` (ingestion only) and `agent_engine()` (what agent tools must use). Queries are T-SQL.
- Re-run ingestion alone with `python Scripts/ingest_legacy_data.py` from the repo root. Scripts import `db` as a sibling module. The table is rebuilt each time (`if_exists="replace"`).
- When adding or renaming a column, update `LEGACY_MAPPING` in the ingest script and the view in the SQL file together. The agent login is explicitly denied the raw table.
- On Apple Silicon, the image runs under amd64 emulation, so enable Rosetta in Docker Desktop.

The agent layer is not written yet. `requirements.txt` pins the planned stack: LangGraph, LangChain with OpenAI, Pinecone or FAISS, and Streamlit. There are no tests or lint config yet.
