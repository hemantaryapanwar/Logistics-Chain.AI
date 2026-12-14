#!/usr/bin/env bash
# Local dev: start SQL Server in Docker, ingest CSV, then create the view + read-only agent login.
# (For Azure SQL, skip Docker: set SQL_PLATFORM=AZURE in .env and run the two python steps.)
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

docker compose up -d
echo "Waiting for SQL Server to become healthy..."
until [ "$(docker inspect -f '{{.State.Health.Status}}' logistics-mssql)" = "healthy" ]; do sleep 3; done

python Scripts/ingest_legacy_data.py
python Scripts/apply_sql_setup.py
echo "✅ Database ready: $SQL_DATABASE on $SQL_SERVER_HOST:$SQL_SERVER_PORT"
