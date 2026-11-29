#!/usr/bin/env bash
# Deploy or update ATS on the VPS. Run as root from the repository clone:
#   /opt/ats/deploy/deploy.sh            # deploy the main branch
#   BRANCH=some-branch /opt/ats/deploy/deploy.sh
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BRANCH="${BRANCH:-main}"
WEB_ROOT="${WEB_ROOT:-/www/wwwroot/ats.olrosa.com}"
API_URL="http://127.0.0.1:8090/docs"
COMPOSE=(docker compose -f "$REPO_DIR/deploy/docker-compose.yml")

cd "$REPO_DIR"
[ -f deploy/.env ] || { echo "deploy/.env is missing (see deploy/.env.example)"; exit 1; }

echo "==> Code: $BRANCH"
git fetch --prune origin
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"
git log -1 --format='    %h %s'

echo "==> Database and API"
"${COMPOSE[@]}" up -d --build

echo "==> Waiting for the API"
for attempt in $(seq 1 90); do
    if curl -fsS -o /dev/null "$API_URL"; then
        echo "    API is up"
        break
    fi
    if [ "$attempt" -eq 90 ]; then
        echo "    API did not start; logs: docker compose -f deploy/docker-compose.yml logs server"
        exit 1
    fi
    sleep 2
done

echo "==> Frontend"
docker run --rm -v "$REPO_DIR/ats-client:/app" -w /app -e VITE_API_URL=/api node:20-alpine \
    sh -c "npm ci --no-audit --no-fund --loglevel=error && npm run build"
mkdir -p "$WEB_ROOT"
# Keep the Let's Encrypt validation directory and the aaPanel marker file.
rsync -a --delete --exclude '.well-known' --exclude '.user.ini' \
    "$REPO_DIR/ats-client/dist/" "$WEB_ROOT/"
# The disk is small: do not keep build leftovers.
rm -rf "$REPO_DIR/ats-client/node_modules" "$REPO_DIR/ats-client/dist"

echo "==> Removing unused images"
docker image prune -f >/dev/null

echo "Done: https://ats.olrosa.com"
