#!/usr/bin/env bash
# Deploy or update ATS on the VPS. Run as root from the repository clone:
#   /opt/ats/deploy/deploy.sh            # deploy the main branch
#   BRANCH=some-branch /opt/ats/deploy/deploy.sh
# Where the application is published (BASE_PATH, PUBLIC_URL) is set in deploy/.env.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BRANCH="${BRANCH:-main}"
WEB_ROOT="${WEB_ROOT:-/www/wwwroot/ats}"
API_URL="http://127.0.0.1:8090/docs"
COMPOSE=(docker compose -f "$REPO_DIR/deploy/docker-compose.yml")

cd "$REPO_DIR"
[ -f deploy/.env ] || { echo "deploy/.env is missing (see deploy/.env.example)"; exit 1; }

# Read one value from deploy/.env without executing the file.
env_value() {
    sed -n "s/^$1=//p" deploy/.env | tail -n 1 | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"
}
BASE_PATH="$(env_value BASE_PATH)"
BASE_PATH="${BASE_PATH:-/}"
PUBLIC_URL="$(env_value PUBLIC_URL)"
case "$BASE_PATH" in
    / | /*/) ;;
    *) echo "BASE_PATH must start and end with '/', got '$BASE_PATH'"; exit 1 ;;
esac

echo "==> Code: $BRANCH"
git fetch --prune origin
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"
git log -1 --format='    %h %s'

# Disk space. Rebuilding the dependency layer puts a whole new image next to the
# running one (the layer, its compressed copy and the unpacked image: ~5 GB with
# TensorFlow), so it needs MIN_FREE_GB; any other change rebuilds just the small layers
# after it. The running image carries the lock file and the Dockerfile it was built from.
UP_TO_DEPENDENCIES='/^RUN pip install -r requirements.lock/q'
deps_hash() {
    { cat server/requirements.lock; sed "$UP_TO_DEPENDENCIES" server/Dockerfile; } \
        | sha256sum | cut -d' ' -f1
}
image_deps_hash() {
    { docker run --rm --entrypoint sh ats-server -c \
        "cat /app/requirements.lock; sed '$UP_TO_DEPENDENCIES' /app/Dockerfile" \
        2>/dev/null || true; } | sha256sum | cut -d' ' -f1
}
NEED_GB=1
if [ "$(image_deps_hash)" != "$(deps_hash)" ]; then
    echo "==> Dependencies changed: removing the build cache of the old ones"
    docker builder prune -f >/dev/null
    NEED_GB="${MIN_FREE_GB:-6}"
fi
FREE_GB="$(df --output=avail -BG "$(docker info --format '{{.DockerRootDir}}')" | tail -n 1 | tr -dc '0-9')"
if [ "$FREE_GB" -lt "$NEED_GB" ]; then
    echo "Only ${FREE_GB} GB free for Docker; building needs about ${NEED_GB} GB."
    echo "The running version is untouched. Free some space and run deploy.sh again."
    exit 1
fi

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

echo "==> Frontend for $BASE_PATH"
docker run --rm -v "$REPO_DIR/ats-client:/app" -w /app \
    -e VITE_BASE_PATH="$BASE_PATH" -e VITE_API_URL="${BASE_PATH}api" node:20-alpine \
    sh -c "npm ci --no-audit --no-fund --loglevel=error && npm run build"
mkdir -p "$WEB_ROOT"
# Keep the Let's Encrypt validation directory and the aaPanel marker file.
rsync -a --delete --exclude '.well-known' --exclude '.user.ini' \
    "$REPO_DIR/ats-client/dist/" "$WEB_ROOT/"
# The disk is small: do not keep build leftovers.
rm -rf "$REPO_DIR/ats-client/node_modules" "$REPO_DIR/ats-client/dist"

echo "==> Removing unused images"
docker image prune -f >/dev/null

if [ -n "$PUBLIC_URL" ]; then
    echo "==> Public check"
    for url in "$PUBLIC_URL" "${PUBLIC_URL}api/docs"; do
        printf '    %s -> ' "$url"
        curl -s -o /dev/null -w '%{http_code}\n' "$url" || echo "unreachable"
    done
fi
echo "Done: ${PUBLIC_URL:-$WEB_ROOT}"
