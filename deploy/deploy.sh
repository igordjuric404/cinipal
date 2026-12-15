#!/usr/bin/env bash
# Deploy from the laptop to a VM, over SSH and scp only:
#   make deploy HOST=<ssh host alias or user@ip> [SSH_CONFIG=<ssh config file>]
# 1. Stop the laptop connector (only one Slack Socket Mode connection may run).
# 2. Copy `git archive HEAD` to ~/cinipal on the VM. The tree there then equals HEAD;
#    only .env, DEPLOYED_COMMIT and e2e/runs/ are kept beside it.
# 3. Copy .env (mode 600) and write DEPLOYED_COMMIT.
# 4. Run deploy/setup-vm.sh on the VM: install Docker, build there, start, wait for health.
# Only committed code is deployed. The last line says "ready".
# Works with the macOS bash 3.2.
set -euo pipefail

HOST="${1:-}"
SSH_CONFIG="${2:-}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
T0=$(date +%s)

log() { printf '%s deploy: %s\n' "$(date -u +%H:%M:%S)" "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

[ -n "$HOST" ] || die "usage: make deploy HOST=<ssh host alias or user@ip> [SSH_CONFIG=<ssh config file>]"
if [ -n "$SSH_CONFIG" ] && [ ! -f "$SSH_CONFIG" ]; then die "no SSH config file at $SSH_CONFIG"; fi
[ -f "$REPO/.env" ] || die "no .env in $REPO"
COMMIT="$(git -C "$REPO" rev-parse HEAD)" || die "no git HEAD in $REPO"

# A fresh SSH login every time, never a shared (ControlMaster) one: a login reused from before
# setup-vm.sh added the user to the docker group would not have that group.
SSH_OPTS=(-o ControlMaster=no -o ControlPath=none)
vm_ssh() { if [ -n "$SSH_CONFIG" ]; then ssh -F "$SSH_CONFIG" "${SSH_OPTS[@]}" "$HOST" "$@"; else ssh "${SSH_OPTS[@]}" "$HOST" "$@"; fi; }
vm_scp() { if [ -n "$SSH_CONFIG" ]; then scp -q -F "$SSH_CONFIG" "${SSH_OPTS[@]}" "$@"; else scp -q "${SSH_OPTS[@]}" "$@"; fi; }

dirty="$(git -C "$REPO" status --porcelain | grep -c . || true)"
[ "$dirty" = 0 ] || log "note: $dirty uncommitted changes are NOT deployed (only commit ${COMMIT:0:12})"

log "checking SSH to $HOST"
vm_ssh true || die "cannot SSH to $HOST"

# ---------------------------------------------------------------- 1. laptop connector
log "step 1/4: stop the laptop connector (only one Slack connection may run)"
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  (cd "$REPO" && docker compose stop connector) >/dev/null 2>&1 || true
  if [ -n "$(docker ps -q --filter label=com.docker.compose.project=cinipal --filter label=com.docker.compose.service=connector 2>/dev/null)" ]; then
    die "the laptop connector still runs; stop it first (docker compose stop connector)"
  fi
  log "the laptop connector is stopped"
else
  log "no Docker on the laptop: nothing to stop"
fi

# ---------------------------------------------------------------- 2. code
log "step 2/4: copy commit ${COMMIT:0:12} (git archive HEAD)"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/cinipal-deploy.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
git -C "$REPO" archive --format=tar -o "$TMP/head.tar" HEAD
vm_ssh 'rm -rf ~/.cinipal-upload && install -d -m 700 ~/.cinipal-upload'
vm_scp "$TMP/head.tar" "$HOST:.cinipal-upload/head.tar"
vm_scp "$REPO/.env" "$HOST:.cinipal-upload/env"

# On the VM: unpack over ~/cinipal, then remove every file that is not in HEAD
# (except .env, DEPLOYED_COMMIT and e2e/runs/). Files that Docker made as root need sudo.
vm_ssh "bash -s -- $COMMIT" <<'REMOTE'
set -euo pipefail
COMMIT="$1"
UP="$HOME/.cinipal-upload"
D="$HOME/cinipal"
mkdir -p "$D"
rm_any() { rm -f -- "$1" 2>/dev/null || sudo -n rm -f -- "$1"; }

tar -tf "$UP/head.tar" | sed -e 's#^\./##' | grep -v '/$' | grep -vx 'pax_global_header' | LC_ALL=C sort -u > "$UP/want.list"
if ! tar -xf "$UP/head.tar" -C "$D" 2>"$UP/tar.err"; then
  sudo -n tar -xf "$UP/head.tar" -C "$D" && sudo -n chown -R "$(id -u):$(id -g)" "$D" \
    || { cat "$UP/tar.err" >&2; exit 1; }
fi
rm -f "$D/pax_global_header"

cd "$D"
find . -mindepth 1 \( -path ./e2e/runs -prune \) -o \( -type f -o -type l \) -print \
  | sed 's#^\./##' | LC_ALL=C sort > "$UP/have.list"
LC_ALL=C comm -13 "$UP/want.list" "$UP/have.list" | grep -vxE '\.env|DEPLOYED_COMMIT' > "$UP/extra.list" || true
n=0
while IFS= read -r f; do
  [ -n "$f" ] || continue
  rm_any "$f"; n=$((n + 1))
done < "$UP/extra.list"
# Empty folders that are not in HEAD.
find . -mindepth 1 -depth -type d -empty ! -path ./e2e/runs ! -path './e2e/runs/*' -print 2>/dev/null \
  | sed 's#^\./##' | while IFS= read -r d; do
      tar -tf "$UP/head.tar" | grep -qx "$d/" || rmdir -- "$d" 2>/dev/null || sudo -n rmdir -- "$d" 2>/dev/null || true
    done

# .env (mode 600, owned by this user) and the deployed commit.
install -m 600 "$UP/env" "$D/.env"
printf '%s\n' "$COMMIT" > "$D/DEPLOYED_COMMIT"
rm -rf "$UP"
echo "unpacked into $D; removed $n old files"
REMOTE

# ---------------------------------------------------------------- 3 + 4. setup on the VM
log "step 3/4: .env copied (mode 600), DEPLOYED_COMMIT written"
log "step 4/4: run deploy/setup-vm.sh on $HOST (install Docker, build, start)"
vm_ssh 'cd ~/cinipal && ./deploy/setup-vm.sh'

log "done in $(( $(date +%s) - T0 )) s: commit ${COMMIT:0:12} runs on $HOST"
echo "ready: Cinipal runs on $HOST"
