#!/usr/bin/env bash
# Runs ON the Oracle VM (Ubuntu 24.04, arm64) from ~/app. Safe to re-run for redeploys.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null; then
  echo "Installing Docker..."
  sudo apt-get update -y
  sudo apt-get install -y docker.io docker-compose-v2
  sudo systemctl enable --now docker
  sudo usermod -aG docker "$USER"
fi

set -a; source .env; set +a
DC="sudo docker compose --env-file .env -f deploy/docker-compose.oracle.yml"  # sudo drops exported vars

$DC build app

# Load the CSV into Azure SQL and (re)apply the view, agent user and audit table.
# The first connection can take up to a minute while the serverless database resumes.
$DC run --rm --no-deps app python Scripts/ingest_legacy_data.py
$DC run --rm --no-deps app python Scripts/apply_sql_setup.py

$DC up -d
echo "✅ Deployed. The app warms itself up (~15 s; the first ever start also downloads the embedding model):"
echo "   https://www.hemantaryapanwar.com/${APP_BASE_PATH:-logistics}"
