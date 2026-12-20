#!/usr/bin/env bash
# Walk-forward evaluation of the thesis on the VPS (lab.walkforward, then lab.stats) in
# the current API image at nice 10, after deploy.sh. The results go to walkforward/ in
# the ats-forward repository and are committed and pushed (an external timestamp):
#
#   nohup /opt/ats/deploy/walkforward.sh 2026-12-18 >> /var/log/ats-walkforward.log 2>&1 &
#
# Extra arguments go to lab.walkforward, e.g. "--families logreg gboost" for a quick
# check; such a run stays in the lab cache volume and is not committed. Fits are cached
# in that volume, so a full run after a quick one fits only what is new. Results are
# never overwritten: a second full run on the same day stops before fitting anything.
set -euo pipefail

END="${1:?usage: walkforward.sh <last day> [lab.walkforward options]}"
shift
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"
env_value() {
    sed -n "s/^$1=//p" deploy/.env | tail -n 1 | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"
}
FORWARD_DIR="$(env_value FORWARD_DIR)"
FORWARD_DIR="${FORWARD_DIR:-/opt/ats-forward}"
NAME="walkforward-$(date -u +%F)"

run() {
    docker compose -f deploy/docker-compose.yml run --rm --no-deps -T \
        -v "$FORWARD_DIR:/forward" server nice -n 10 "$@"
}

if [ "$#" -gt 0 ]; then
    OUT=".lab_cache/walkforward/$NAME-check.json"
    echo "==> $(date -u +%FT%TZ) walk-forward check to $END ($*), not committed"
    run python -m lab.walkforward --end "$END" --out "$OUT" --verbose "$@"
    run python -m lab.stats --report "$OUT"
    echo "==> $(date -u +%FT%TZ) check done"
    exit 0
fi

mkdir -p "$FORWARD_DIR/walkforward"
OUT="/forward/walkforward/$NAME.json"
echo "==> $(date -u +%FT%TZ) walk-forward to $END"
run python -m lab.walkforward --end "$END" --out "$OUT" --verbose
run python -m lab.stats --report "$OUT"

# The clone is shared with forward.sh and mirror.sh: commit when neither runs.
exec 9>/run/lock/ats-forward.lock
flock -w 900 9 || { echo "a forward or mirror run is still going"; exit 1; }
export GIT_SSH_COMMAND="ssh -i /root/.ssh/ats_forward_deploy -o IdentitiesOnly=yes -o UserKnownHostsFile=/root/.ssh/known_hosts_github"
git -C "$FORWARD_DIR" pull -q --ff-only || echo "    pull failed, going on with the local clone"
git -C "$FORWARD_DIR" add walkforward
git -C "$FORWARD_DIR" -c user.name="ATS forward (server)" -c user.email=alex223437@gmail.com \
    commit -q -m "Walk-forward to $END ($NAME)"
git -C "$FORWARD_DIR" push -q origin main
echo "==> $(date -u +%FT%TZ) pushed $(git -C "$FORWARD_DIR" log --oneline -1)"
