#!/usr/bin/env bash
# Run from your laptop: syncs the working tree and .env to the Oracle VM, then deploys.
#   ORACLE_HOST=<public ip> ORACLE_KEY=~/.ssh/oracle.key ./deploy/deploy_oracle.sh
set -euo pipefail
cd "$(dirname "$0")/.."

: "${ORACLE_HOST:?set ORACLE_HOST to the VM public IP}"
: "${ORACLE_KEY:?set ORACLE_KEY to the private key path}"
ORACLE_USER=${ORACLE_USER:-ubuntu}
[ -f .env ] || { echo ".env missing"; exit 1; }
grep -q '^SQL_PLATFORM=AZURE' .env || echo "⚠️  .env does not set SQL_PLATFORM=AZURE (the compose file forces it on the VM)."

SSH_OPTS=(-i "$ORACLE_KEY" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10)
TARGET="$ORACLE_USER@$ORACLE_HOST"

# Fresh Ubuntu images have no rsync
ssh "${SSH_OPTS[@]}" "$TARGET" "command -v rsync >/dev/null || (sudo apt-get update -qq && sudo apt-get install -y -qq rsync)"

rsync -az --delete -e "ssh ${SSH_OPTS[*]}" \
  --exclude .git --exclude .venv --exclude .env --exclude '__pycache__' --exclude .DS_Store \
  --exclude .claude --exclude .agents --exclude node_modules --exclude .wrangler \
  --exclude privatekey --exclude "*.key" --exclude "*.pem" \
  ./ "$TARGET":app/
scp "${SSH_OPTS[@]}" .env "$TARGET":app/.env
ssh "${SSH_OPTS[@]}" "$TARGET" "chmod 600 app/.env && bash app/deploy/oracle_bootstrap.sh"
