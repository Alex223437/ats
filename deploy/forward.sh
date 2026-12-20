#!/usr/bin/env bash
# Forward test, once per trading day after the US close (cron on the VPS, see README):
# the frozen strategies' positions for the next open go to the journal in the
# ats-forward repository, which is committed and pushed (an external timestamp).
# Missed trading days are caught up in order; a day whose bars are not final yet
# is left for the next run.
#
# Settings in deploy/.env: FORWARD_IMAGE (the pinned image the strategies run with),
# FORWARD_REGISTRY (the freeze inside the clone, e.g. frozen/2026-12-18) and
# FORWARD_DIR (the clone of ats-forward, default /opt/ats-forward). Pushing uses the
# deploy key /root/.ssh/ats_forward_deploy, which can write to that repository only.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"
env_value() {
    sed -n "s/^$1=//p" deploy/.env | tail -n 1 | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"
}
FORWARD_IMAGE="$(env_value FORWARD_IMAGE)"
FORWARD_REGISTRY="$(env_value FORWARD_REGISTRY)"
FORWARD_DIR="$(env_value FORWARD_DIR)"
FORWARD_DIR="${FORWARD_DIR:-/opt/ats-forward}"
[ -n "$FORWARD_IMAGE" ] || { echo "set FORWARD_IMAGE in deploy/.env"; exit 1; }
[ -n "$FORWARD_REGISTRY" ] || { echo "set FORWARD_REGISTRY in deploy/.env"; exit 1; }
IMAGE_ID="$(docker image inspect --format '{{.Id}}' "$FORWARD_IMAGE")"

# One run at a time with mirror.sh: both commit to the same clone.
exec 9>/run/lock/ats-forward.lock
flock -w 900 9 || { echo "another forward or mirror run is still going"; exit 1; }

export GIT_SSH_COMMAND="ssh -i /root/.ssh/ats_forward_deploy -o IdentitiesOnly=yes -o UserKnownHostsFile=/root/.ssh/known_hosts_github"
# A failed pull (GitHub down, a diverged clone) must not stop the run: the records
# are written locally and pushed by a later run.
git -C "$FORWARD_DIR" pull -q --ff-only || echo "    pull failed, going on with the local clone"

echo "==> $(date -u +%FT%TZ) forward run ($FORWARD_IMAGE, $FORWARD_REGISTRY)"
status=0
docker compose -f deploy/docker-compose.yml --profile forward run --rm -T \
    -e ATS_IMAGE="$FORWARD_IMAGE@$IMAGE_ID" forward \
    python -m lab.forward run --registry "/forward/$FORWARD_REGISTRY" --journal /forward/journal \
    || status=$?

# Records written before a failure (e.g. one day without data) are published as well.
# Until the first record there is no journal directory to add.
if [ -d "$FORWARD_DIR/journal" ]; then
    git -C "$FORWARD_DIR" add journal
fi
if git -C "$FORWARD_DIR" diff --cached --quiet; then
    echo "    no new records"
else
    git -C "$FORWARD_DIR" -c user.name="ATS forward (server)" -c user.email=alex223437@gmail.com \
        commit -q -m "Journal $(date -u +%F)"
fi
# Pushes commits an earlier failed push left behind as well.
if [ "$(git -C "$FORWARD_DIR" rev-list --count origin/main..HEAD)" -gt 0 ]; then
    git -C "$FORWARD_DIR" push -q origin main
    echo "    pushed $(git -C "$FORWARD_DIR" log --oneline -1)"
fi
exit "$status"
