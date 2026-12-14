# Logistics-Chain.AI

An AI dispatch assistant for cold-chain logistics. A dispatcher asks questions in plain English; a LangGraph agent answers by querying fleet telemetry in SQL Server, retrieving the operations SOP from Pinecone, and checking live weather on the route.

## Architecture

```
Streamlit UI (src/ui.py)
   │
   ▼
LangGraph agent (src/orchestrator.py) ── LLM: DeepSeek | OpenAI | Ollama
   │  tools (src/agent_tools.py)
   ├── query_telemetry_db        → SQL Server: FDE_VIEWS.VW_ACTIVE_FLEET (read-only login)
   ├── search_compliance_sop     → Pinecone index of Data/Policy/*.md
   └── fetch_corridor_conditions → Open-Meteo live weather API
   │
   ▼
AUDIT.AgentAuditLog  ← every tool call and answer (agent can insert, never read)
```

The agent's database login can read only the semantic view. It cannot read the raw table, modify anything, or read the audit log.

## Setup

Requirements: Python 3.12+, Docker Desktop (enable Rosetta on Apple Silicon), Microsoft ODBC Driver 18.

```bash
# ODBC driver (macOS)
brew tap microsoft/mssql-release https://github.com/Microsoft/homebrew-mssql-release
HOMEBREW_ACCEPT_EULA=Y brew install msodbcsql18

# Python environment
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Configuration: fill in passwords and API keys
cp .env.example .env
```

## Run

```bash
./Scripts/setup_db.sh                    # start SQL Server, load CSV, create view, login and audit table
python Scripts/ingest_sop_pineconde.py   # embed the SOP into Pinecone
streamlit run src/ui.py                  # open http://localhost:8501
```

For a terminal chat instead of the UI: `python src/orchestrator.py`.

## Configuration

| Variable | Purpose |
|---|---|
| `Agent_llm` | `DEEPSEEK`, `OPENAI` or `OLLAMA` (default) |
| `Embeddings_model` | `LOCAL` (default, `Local_Embedding_Model`) or `OPENAI` |
| `SQL_*` | Database host, port, name and the admin and agent logins |
| `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `PINECONE_API_KEY` | Provider keys |

## Data

Fleet telemetry: [Kaggle logistics and supply chain dataset](https://www.kaggle.com/datasets/datasetengineer/logistics-and-supply-chain-dataset). Based on [cold-chain-logistics-FDE-Project](https://github.com/nimowhyca/cold-chain-logistics-FDE-Project).

## Deploy: Oracle Cloud + Azure SQL + Cloudflare

Served at `https://www.hemantaryapanwar.com/logistics`, all on free tiers:

```
www.hemantaryapanwar.com/            -> Cloudflare -> Vercel (main site)
www.hemantaryapanwar.com/logistics*  -> Cloudflare Worker -> Cloudflare Tunnel -> Oracle VM (Streamlit)
                                                                                      |
                                                                          Azure SQL Database (free offer)
```

One-time setup:

1. **Azure SQL:** create a database with the free offer applied. Under Networking, allow the Oracle VM's public IP. In `.env`, set `SQL_PLATFORM=AZURE`, `SQL_SERVER_HOST=<server>.database.windows.net`, `SQL_DATABASE`, and `SQL_ADMIN_USER`/`SQL_ADMIN_PASSWORD` to the server admin.
2. **Oracle VM:** create an Ampere A1 (`VM.Standard.A1.Flex`, 4 OCPU / 24 GB) Ubuntu 24.04 instance with a public IP. No ingress rules are needed beyond SSH.
3. **Cloudflare Tunnel:** under Zero Trust -> Networks -> Tunnels, create a cloudflared tunnel. Put its token in `.env` as `CLOUDFLARE_TUNNEL_TOKEN`. Add the public hostname `logistics-origin.hemantaryapanwar.com` -> `http://app:8501`.
4. **Cloudflare Worker:** `cd deploy/cloudflare-worker && npx wrangler deploy` routes `www.hemantaryapanwar.com/logistics*` to the tunnel.

Deploy, and redeploy after changes:

```bash
ORACLE_HOST=<vm ip> ORACLE_KEY=~/.ssh/<oracle key> ./deploy/deploy_oracle.sh
```

This syncs the working tree and `.env` to the VM. `deploy/oracle_bootstrap.sh` then installs Docker, builds the image, loads the CSV into Azure SQL, applies `Scripts/setup_security_and_view.sql` through `Scripts/apply_sql_setup.py`, and starts the app and tunnel from `deploy/docker-compose.oracle.yml`. On start, the container runs `Scripts/warmup_app.py`, which loads the agent and embedding model (about 15 s) before the first visitor.
