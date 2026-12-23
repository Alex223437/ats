#!/usr/bin/env bash
# Paper mirror of one frozen strategy, every trading day before the US open (cron on the
# VPS, see README): the fills of the previous orders are reconciled, market orders for
# today's open go to the mirror's own Alpaca paper account, and the record is
# committed to the ats-forward repository next to the journal. A second cron run before
# the open does nothing after a successful first one and finishes the work of a failed
# one (orders already sent are found by their client ids, not sent twice).
# Extra arguments go to `python -m lab.mirror run` (e.g. --dry-run).
#
# Settings in deploy/.env: MIRROR_IMAGE (the pinned image the mirror runs with),
# MIRROR_ALPACA_API_KEY and MIRROR_ALPACA_API_SECRET (the mirror's paper account, never
# the platform's), FORWARD_REGISTRY and FORWARD_DIR as for forward.sh.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"
env_value() {
    sed -n "s/^$1=//p" deploy/.env | tail -n 1 | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"
}
MIRROR_IMAGE="$(env_value MIRROR_IMAGE)"
FORWARD_REGISTRY="$(env_value FORWARD_REGISTRY)"
FORWARD_DIR="$(env_value FORWARD_DIR)"
FORWARD_DIR="${FORWARD_DIR:-/opt/ats-forward}"
[ -n "$MIRROR_IMAGE" ] || { echo "set MIRROR_IMAGE in deploy/.env"; exit 1; }
[ -n "$FORWARD_REGISTRY" ] || { echo "set FORWARD_REGISTRY in deploy/.env"; exit 1; }
IMAGE_ID="$(docker image inspect --format '{{.Id}}' "$MIRROR_IMAGE")"

# One run at a time with forward.sh: both commit to the same clone.
exec 9>/run/lock/ats-forward.lock
flock -w 900 9 || { echo "another forward or mirror run is still going"; exit 1; }

export GIT_SSH_COMMAND="ssh -i /root/.ssh/ats_forward_deploy -o IdentitiesOnly=yes -o UserKnownHostsFile=/root/.ssh/known_hosts_github"
export GIT_AUTHOR_NAME="ATS forward (server)" GIT_AUTHOR_EMAIL=alex223437@gmail.com
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
# A failed pull must not stop the run, a commit made elsewhere must not part the clone from
# GitHub (see forward.sh).
if ! git -C "$FORWARD_DIR" pull -q --rebase; then
    git -C "$FORWARD_DIR" rebase --abort 2>/dev/null || true
    echo "    pull failed, going on with the local clone"
fi

echo "==> $(date -u +%FT%TZ) mirror run ($MIRROR_IMAGE)"
status=0
docker compose -f deploy/docker-compose.yml --profile mirror run --rm -T \
    -e ATS_IMAGE="$MIRROR_IMAGE@$IMAGE_ID" mirror \
    python -m lab.mirror run --strategy gboost --registry "/forward/$FORWARD_REGISTRY" \
    --journal /forward/journal --mirror /forward/mirror "$@" \
    || status=$?

# A record is written only after its orders were sent: publish it even if a later step
# failed. Until the first record there is no mirror directory to add.
if [ -d "$FORWARD_DIR/mirror" ]; then
    git -C "$FORWARD_DIR" add mirror
fi
if git -C "$FORWARD_DIR" diff --cached --quiet; then
    echo "    no new record"
else
    git -C "$FORWARD_DIR" commit -q -m "Mirror $(date -u +%F)"
fi
# Pushes commits an earlier failed push left behind as well.
if [ "$(git -C "$FORWARD_DIR" rev-list --count origin/main..HEAD)" -gt 0 ]; then
    git -C "$FORWARD_DIR" push -q origin main
    echo "    pushed $(git -C "$FORWARD_DIR" log --oneline -1)"
fi
exit "$status"
