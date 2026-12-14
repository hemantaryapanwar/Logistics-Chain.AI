# Logistics-Chain.AI

An AI dispatch assistant for cold-chain (refrigerated) logistics. Ask a question in plain English and a LangGraph agent answers. It queries fleet telemetry in SQL, checks live weather on the route and cites the company's operating procedure (SOP).

**Live demo:** [hemantaryapanwar.com/logistics](https://www.hemantaryapanwar.com/logistics)

> *"How many High Risk shipments need Tier 2 escalation? Show the 5 with the highest delay probability."*
>
> The agent returns an executive summary, a telemetry table and an action plan with an SOP citation.

## How it works

```
Streamlit UI ──► LangGraph agent (DeepSeek)
                   ├─ query_telemetry_db        → SQL Server / Azure SQL (read-only view)
                   ├─ fetch_corridor_conditions → Open-Meteo live weather
                   └─ search_compliance_sop     → Pinecone vector search over the SOP
                   ▼
            Audit log (every tool call and answer; the agent can write but never read it)
```

The agent's database login can read only one semantic view. It cannot touch the raw table or the audit log.

## Tech stack

| Layer | Tools |
|---|---|
| Agent | LangGraph, LangChain, DeepSeek (OpenAI and Ollama also supported) |
| Retrieval | Pinecone, `BAAI/bge-m3` embeddings |
| Data | SQL Server 2022 (local Docker) or Azure SQL Database |
| UI | Streamlit |
| Hosting | Docker on Oracle Cloud, Cloudflare Tunnel and Worker |

## Data

- **Fleet telemetry:** [Logistics and Supply Chain Dataset](https://www.kaggle.com/datasets/datasetengineer/logistics-and-supply-chain-dataset) on Kaggle. 32,065 hourly records (Jan 2021 – Aug 2024) with GPS, cargo temperature, risk class, delay probability and port congestion. It's loaded under deliberately messy legacy column names, then exposed through a clean view.
- **Operating procedure:** [Data/Policy/Cold_Chain_Policy.md](Data/Policy/Cold_Chain_Policy.md), embedded into Pinecone.

## Run locally

Requires Python 3.12, Docker and Microsoft ODBC Driver 18 (`brew install msodbcsql18`).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                     # add passwords and API keys

./Scripts/setup_db.sh                    # SQL Server in Docker, load the CSV, create the view and logins
python Scripts/ingest_sop_pineconde.py   # embed the SOP into Pinecone
streamlit run src/ui.py                  # http://localhost:8501
```

To use Azure SQL instead of Docker, set `SQL_PLATFORM=AZURE` and the Azure host and credentials in `.env`.

## Deploy

`./deploy/deploy_oracle.sh` copies the project to an Oracle Cloud VM, then builds and starts the app and a Cloudflare Tunnel with Docker Compose. A Cloudflare Worker ([deploy/cloudflare-worker](deploy/cloudflare-worker)) serves it at `/logistics` on the main domain. See [deploy/](deploy) for details.

## Project layout

```
src/        Streamlit UI, LangGraph orchestrator, agent tools, system prompt
Scripts/    Database setup, CSV ingestion, SOP embedding, app warm-up
deploy/     Oracle VM compose and scripts, Cloudflare Worker
Data/       Kaggle CSV and the cold-chain SOP
```

## Credits

Inspired by [cold-chain-logistics-FDE-Project](https://github.com/nimowhyca/cold-chain-logistics-FDE-Project).
