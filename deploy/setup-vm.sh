#!/usr/bin/env bash
# Set up and start Cinipal on this VM. Run it in the unpacked code folder, with .env next to it:
#   cd ~/cinipal && ./deploy/setup-vm.sh
# Steps: install Docker (deploy/bootstrap.sh, with sudo), .env to mode 600, build the images
# here, start everything (test hooks off, the person is invited, like `make up`), wait until
# all 4 services are healthy and the connector is connected to Slack. The last line says "ready".
# Safe to run again (an update runs the same steps).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
DIR="$(pwd)"
ME="$(id -un)"
SERVICES="lgtm orders-sync standin connector"
T0=$(date +%s)

log() { printf '%s setup-vm: %s\n' "$(date -u +%H:%M:%S)" "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }
as_root() { if [ "$(id -u)" = 0 ]; then "$@"; else sudo -n "$@"; fi; }

[ -f "$DIR/.env" ] || die "no .env in $DIR. Copy it next to the code first."
[ -f "$DIR/docker-compose.yml" ] || die "$DIR is not the Cinipal code folder"
chmod 600 "$DIR/.env"
for k in SLACK_TEAM_DOMAIN SLACK_BOT_TOKEN SLACK_APP_TOKEN STANDIN_SLACK_BOT_TOKEN; do
  grep -Eq "^${k}=.+" "$DIR/.env" || die ".env has no value for $k"
done

# ---------------------------------------------------------------- 1. Docker
if [ "${CINIPAL_SETUP_STEP:-1}" = 1 ]; then
  log "step 1/4: Docker, compose and make (deploy/bootstrap.sh)"
  as_root bash "$DIR/deploy/bootstrap.sh" "$ME" || die "bootstrap failed (passwordless sudo is needed)"
  if ! docker info >/dev/null 2>&1; then
    # This login started before $ME joined the docker group. Go on in a fresh login.
    log "the docker group is new for $ME: going on in a fresh login"
    exec sudo -n -u "$ME" -H env CINIPAL_SETUP_STEP=2 bash "$DIR/deploy/setup-vm.sh"
  fi
fi
docker info >/dev/null 2>&1 || die "user $ME cannot use Docker"
[ -f "$DIR/DEPLOYED_COMMIT" ] && log "code: commit $(tr -d '[:space:]' < "$DIR/DEPLOYED_COMMIT")"

# ---------------------------------------------------------------- 2. build (on this VM)
log "step 2/4: build the images here ($(uname -m))"
make -C "$DIR" --no-print-directory build
make -C "$DIR" --no-print-directory check-model-config

# ---------------------------------------------------------------- 3. start
# The normal settings, like `make up`: test hooks off, the person is invited.
log "step 3/4: start (docker compose up -d --wait)"
export E2E_TEST_HOOKS=0 CINIPAL_LEGACY_EVENTS_OPEN=0 STANDIN_INVITE_HUMAN=1 CINIPAL_DEMO_PROFILE=1
docker compose --project-directory "$DIR" up -d --wait --wait-timeout 600

# ---------------------------------------------------------------- 4. health
log "step 4/4: wait for all 4 services and the Slack connection"
healthy() {
  local s id h
  for s in $SERVICES; do
    id="$(docker compose --project-directory "$DIR" ps -q "$s" 2>/dev/null | head -n 1)"
    [ -n "$id" ] || return 1
    h="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$id" 2>/dev/null || true)"
    [ "$h" = healthy ] || return 1
  done
  curl -s --max-time 5 http://127.0.0.1:8070/healthz | grep -Eq '"socket_mode": ?"connected"'
}
i=0
until healthy; do
  i=$((i + 1))
  [ "$i" -lt 60 ] || { docker compose --project-directory "$DIR" ps; die "not healthy after 5 min"; }
  sleep 5
done
docker compose --project-directory "$DIR" ps --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}'
log "all 4 services healthy, connector connected to Slack, in $(( $(date +%s) - T0 )) s"
echo "Cinipal is ready on $(hostname)"
