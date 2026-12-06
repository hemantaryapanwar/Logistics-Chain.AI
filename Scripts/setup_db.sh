#!/usr/bin/env bash
# Start local SQL Server, ingest CSV, then create the view + read-only agent login.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

docker compose up -d
echo "Waiting for SQL Server to become healthy..."
until [ "$(docker inspect -f '{{.State.Health.Status}}' logistics-mssql)" = "healthy" ]; do sleep 3; done

python Scripts/ingest_legacy_data.py

docker cp Scripts/setup_security_and_view.sql logistics-mssql:/tmp/setup.sql
docker exec logistics-mssql /opt/mssql-tools18/bin/sqlcmd -C -b -S localhost \
  -U "$SQL_ADMIN_USER" -P "$SQL_ADMIN_PASSWORD" \
  -v DB="$SQL_DATABASE" AGENT_USER="$SQL_AGENT_USER" AGENT_PASSWORD="$SQL_AGENT_PASSWORD" \
  -i /tmp/setup.sql
echo "✅ Database ready: $SQL_DATABASE on $SQL_SERVER_HOST:$SQL_SERVER_PORT"
