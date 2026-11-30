#!/usr/bin/env bash
# Deploy the latest code from GitHub. Run on the VM:  bash ~/Drishti/deploy/azure/update.sh
set -euo pipefail
cd "$HOME/Drishti"
git pull -q --ff-only
cd deploy/azure
test -f .env || { echo "missing deploy/azure/.env"; exit 1; }
sudo docker compose up -d --build
sudo docker image prune -f >/dev/null
sudo docker compose ps
