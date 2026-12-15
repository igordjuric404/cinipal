#!/usr/bin/env bash
# Feature D1 test: deploy to a simulated VM (docs/night-plan.md, section D1). LOCKED.
#
#   bash e2e/deploy_check.sh        (or: make e2e-deploy)     runs on the HOST, from any folder
#
# Works with bash 3.2 (macOS). Needs: docker, ssh, ssh-keygen, scp, tar, gzip, git, python3, shasum.
# The builder contract is in docs/test-contract-cd.md (section D1).
#
# The simulated VMs are privileged Ubuntu 24.04 containers (deploy/sim) with sshd. Their
# container names are random and differ from the SSH host aliases (cinipal-vm-sim,
# cinipal-vm-sim2), so a deploy can reach them only over SSH. /var/lib/docker and
# /var/lib/containerd are on volumes.
#
# Checks: 1 fresh VM; 2 fresh deploy (<= 1200 s) and 2p its proof (laptop `docker events` show
# no exec/cp/save/export on the sim container; the VM has its own build cache); 3a-3h on the VM
# (commit and the full file tree = `git archive HEAD`, .env, pins, no token in any layer of the
# 5 cinipal images or lgtm, ports, listeners, restart policy, test hook off); 4 laptop connector
# stopped, then (whole laptop stack stopped) the strict happy path on the VM; 5 "reboot" (healthy
# <= 300 s) and the happy path again; 6 second deploy (<= 300 s) with proof and tree; 7 bundle
# path on a second fresh VM, with the same proof and checks 3a-3h; 8 teardown (laptop healthy).
# Token scan: `docker save` is read as a tar stream on the host; every member is decompressed
# (gzip or zstd, found by its magic bytes) and searched for the exact .env token values (every
# image) and for real token shapes (the 5 cinipal images). Plain prefixes like `xoxb-` are not
# used: slack_sdk and slack_bolt hold them in their own code.
#
# Exit codes: 0 all passed, 1 a check failed, 2 the environment was not ready, 3 lock mismatch.
# Expected first failure on today's code (D1 is not built): check 2 FAILS ("there is no deploy
# rule": the deploy/ folder exists, so make says "Nothing to be done for `deploy'" and exits 0).
# Check 7b fails with "make bundle exit 2" (no rule to make target `bundle').
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

py() { PYTHONDONTWRITEBYTECODE=1 python3 -B "$@"; }
rand_hex() { od -An -N6 -tx1 /dev/urandom | tr -d ' \n'; }

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="$REPO/e2e/runs/$STAMP-deploy"
LOG_DIR="$RUN_DIR/logs"
SIM_DIR="$REPO/.deploy-sim"
SSH_CFG="$SIM_DIR/ssh_config"
KEY="$SIM_DIR/id_ed25519"
TOKENS="$SIM_DIR/tokens.txt"
HEAD_TAR="$SIM_DIR/head.tar"
SIM_IMAGE="cinipal-vm-sim:test"
SIM_LABEL="cinipal.test=deploy-sim"
VM1_HOST="cinipal-vm-sim"; VM2_HOST="cinipal-vm-sim2"          # SSH aliases (what the deploy gets)
RUN_ID="$(rand_hex)"
VM1_CT="cinipal-sim-$RUN_ID-a"; VM2_CT="cinipal-sim-$RUN_ID-b"   # container names (never given to the deploy)
VM1_VOLS="cinipal-sim-$RUN_ID-a-docker cinipal-sim-$RUN_ID-a-containerd"
VM2_VOLS="cinipal-sim-$RUN_ID-b-docker cinipal-sim-$RUN_ID-b-containerd"
PORT1=2222; PORT2=2223
VM_CODE="/home/cinipal/cinipal"
RUNTIME_EXTRA="files .env DEPLOYED_COMMIT; folder e2e/runs/"   # the only paths allowed beside git archive HEAD
LIMIT_FRESH=1200; LIMIT_UPDATE=300; LIMIT_REBOOT=300; LIMIT_HAPPY=1500; LIMIT_SETUP=1200
MIN_FREE_KB=$((20 * 1024 * 1024)); MIN_MEM_BYTES=$((7 * 1024 * 1024 * 1024))
SHAPE_RE='xoxb-[0-9]{8,}-[0-9]{8,}-[A-Za-z0-9]{16,}|xapp-[0-9]+-[A-Z0-9]{8,}-[0-9]{8,}-[a-f0-9]{32,}|sk-ant-[a-z]{2,}[0-9]{2}-[A-Za-z0-9_-]{40,}'
CINIPAL_IMAGES="agent connector standin e2e orders-sync"
HAPPY_CMD="cd $VM_CODE && make e2e-strict AGENT=real CLICK=inject"

FAILED=0; FINAL=0; TOUCHED_LAPTOP=0; P=""; EV_PID=""
T_START=$(date +%s)

# ---------------------------------------------------------------- lock (exit 3)

lock_check() {
  local rc=0
  (cd "$REPO/e2e" && py -c 'from lib.lock import check_lock; check_lock()') >/dev/null 2>&1 || rc=$?
  [ "$rc" = 0 ] && return 0
  if [ "$rc" = 3 ]; then echo "LOCK MISMATCH: e2e/LOCK.sha256 does not match (run lib/lock.py for details)"; exit 3; fi
  # lib/lock.py could not run on the host (missing module or package): check the whole list with shasum.
  if [ -f "$REPO/e2e/LOCK.sha256" ] && (cd "$REPO" && shasum -a 256 -c e2e/LOCK.sha256 >/dev/null 2>&1); then
    return 0
  fi
  echo "LOCK MISMATCH: check_lock() gave exit $rc and shasum -c did not pass"
  exit 3
}
lock_check

mkdir -p "$LOG_DIR" "$SIM_DIR"
: > "$RUN_DIR/checks.tsv"
: > "$RUN_DIR/notes.txt"
PY_DIR="$SIM_DIR/py"
mkdir -p "$PY_DIR"

note() { printf '%s\n' "$*" >> "$RUN_DIR/notes.txt"; echo "note: $*"; }

# The simulated VM is outside e2e/, so check_lock() does not see it. Check its lines always.
sim_lock_check() {
  local lockf="$REPO/e2e/LOCK.sha256" listed have f
  if [ ! -f "$lockf" ]; then
    note "e2e/LOCK.sha256 is missing (allowed only with E2E_LOCK_REQUIRED=0): deploy/sim is not checked"
    return 0
  fi
  grep -E '^[0-9a-f]{64} [ *]deploy/sim/' "$lockf" > "$SIM_DIR/sim.lock" || true
  listed="$(awk '{p=$2; sub(/^\*/, "", p); print p}' "$SIM_DIR/sim.lock" | sort)"
  have="$(cd "$REPO" && find deploy/sim -type f ! -name .DS_Store | sort)"
  if [ -z "$listed" ]; then echo "LOCK MISMATCH: no deploy/sim file is in e2e/LOCK.sha256"; exit 3; fi
  if [ "$listed" != "$have" ]; then
    echo "LOCK MISMATCH: the deploy/sim files differ from the lock list"
    printf 'listed: %s\nfound:  %s\n' "$(echo $listed)" "$(echo $have)"
    exit 3
  fi
  if ! (cd "$REPO" && shasum -a 256 -c "$SIM_DIR/sim.lock" >/dev/null 2>&1); then
    echo "LOCK MISMATCH: a deploy/sim file has another sha256 than in e2e/LOCK.sha256"
    exit 3
  fi
  return 0
}
sim_lock_check

# Small Python helpers, written to files (bash 3.2 parses heredocs inside $(...) badly).
cat > "$PY_DIR/tokens.py" <<'PY'
import os, sys
sys.path.insert(0, os.path.join(sys.argv[1], "e2e"))
from lib.config import TOKEN_KEYS, load_dotenv
found = load_dotenv()
vals = [v for v in (found.get(k, "") for k in TOKEN_KEYS) if len(v) > 8]
fd = os.open(sys.argv[2], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    f.write("".join(v + "\n" for v in vals))
print(len(vals))
PY
cat > "$PY_DIR/scan.py" <<'PY'
"""scan.py tar|raw <token file> <shape regex or ''>  (data on stdin)
tar: a tar stream (docker save, or a bundle); each member is decompressed by its magic
bytes (gzip, zstd) and searched. raw: stdin is searched as it is.
Prints: members=N gzip=G zstd=Z exact=E shaped=S [samples=...] [error=...]"""
import re, sys, tarfile, zlib
mode, tok_path, shape_src = sys.argv[1], sys.argv[2], sys.argv[3]
tokens = [l.rstrip(b"\r\n") for l in open(tok_path, "rb") if l.strip()]
shape = re.compile(shape_src.encode()) if shape_src else None
try:
    from compression import zstd as zstd_std          # Python 3.14+
except ImportError:
    zstd_std = None
try:
    import zstandard as zstd_pkg
except ImportError:
    zstd_pkg = None
KEEP = max([len(t) for t in tokens] + [512])
stats = {"members": 0, "gzip": 0, "zstd": 0, "exact": 0, "shaped": 0}
samples, errors = [], []

class Scan:
    def __init__(self):
        self.tail = b""
    def feed(self, chunk):
        if not chunk:
            return
        buf = self.tail + chunk
        new_from = len(self.tail)
        for t in tokens:
            i = buf.find(t)
            while i != -1:
                if i + len(t) > new_from:
                    stats["exact"] += 1
                i = buf.find(t, i + 1)
        if shape:
            for m in shape.finditer(buf):
                if m.end() > new_from:
                    stats["shaped"] += 1
                    s = m.group(0)
                    if len(samples) < 3 and not any(t in s for t in tokens):
                        samples.append(s[:14].decode(errors="replace") + f"...({len(s)} chars)")
        self.tail = buf[-KEEP:]

def decompressor(head):
    if head[:2] == b"\x1f\x8b":
        stats["gzip"] += 1
        return "gzip", zlib.decompressobj(16 + zlib.MAX_WBITS)
    if head[:4] == b"\x28\xb5\x2f\xfd":
        stats["zstd"] += 1
        if zstd_std is not None:
            return "zstd", zstd_std.ZstdDecompressor()
        if zstd_pkg is not None:
            return "zstd", zstd_pkg.ZstdDecompressor().decompressobj()
        raise RuntimeError("a zstd layer, and no zstd module in this Python")
    return "raw", None

def scan_file(f):
    sc = Scan()
    buf = f.read(1 << 20)
    _, d = decompressor(buf[:4])
    while buf:
        if d is None:                                  # plain bytes
            sc.feed(buf)
            buf = f.read(1 << 20)
            continue
        if getattr(d, "eof", False):                   # a gzip member or zstd frame ended:
            _, d = decompressor(buf[:4])               # the next bytes start a new one, or are plain
            continue
        sc.feed(d.decompress(buf))
        rest = getattr(d, "unused_data", b"") if getattr(d, "eof", False) else b""
        buf = rest if rest else f.read(1 << 20)

try:
    if mode == "raw":
        stats["members"] = 1
        scan_file(sys.stdin.buffer)
    else:
        with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as tf:
            for m in tf:
                stats["members"] += 1
                Scan().feed(m.name.encode())
                if m.isfile():
                    fo = tf.extractfile(m)
                    if fo is not None:
                        scan_file(fo)
except Exception as e:  # noqa: BLE001 - an unread image is a failure
    errors.append(f"{type(e).__name__}: {e}"[:200])
out = " ".join(f"{k}={v}" for k, v in stats.items())
if samples:
    out += " samples=" + ",".join(samples)
if errors:
    out += " error=" + "; ".join(errors).replace(" ", "_")
print(out)
PY
cat > "$PY_DIR/tree.py" <<'PY'
"""tree.py <git archive tar> <VM sha256sum list> <VM symlink list>
The VM tree must equal git archive HEAD: same files, same sha256, same symlinks.
Allowed beside it: .env, DEPLOYED_COMMIT, and anything under e2e/runs/."""
import hashlib, sys, tarfile
EXTRA_FILES = {".env", "DEPLOYED_COMMIT"}
EXTRA_DIRS = ("e2e/runs/",)
def norm(p):
    p = p.strip()
    while p.startswith("./"):
        p = p[2:]
    return p
def allowed(p):
    return p in EXTRA_FILES or p.startswith(EXTRA_DIRS)
want, want_links = {}, set()
with tarfile.open(sys.argv[1], "r:") as tf:
    for m in tf:
        name = norm(m.name)
        if m.isfile() and not allowed(name):
            want[name] = hashlib.sha256(tf.extractfile(m).read()).hexdigest()
        elif m.issym() and not allowed(name):
            want_links.add(name)
have = {}
for line in open(sys.argv[2], errors="replace"):
    line = line.rstrip("\n")
    if len(line) < 66:
        continue
    digest, name = line[:64], norm(line[64:].lstrip(" *"))
    if not allowed(name):
        have[name] = digest
have_links = {norm(l) for l in open(sys.argv[3], errors="replace") if l.strip()}
have_links = {l for l in have_links if not allowed(l)}
missing = sorted(set(want) - set(have))
extra = sorted(set(have) - set(want))
changed = sorted(p for p in set(want) & set(have) if want[p] != have[p])
link_diff = sorted(want_links ^ have_links)
parts = []
for label, items in (("missing", missing), ("extra", extra), ("changed", changed), ("symlinks differ", link_diff)):
    if items:
        parts.append(f"{len(items)} {label}: {items[:6]}")
print(f"{len(want)}|" + "; ".join(parts))
PY
cat > "$PY_DIR/events.py" <<'PY'
"""events.py <docker events json file> <container id> <container name>
Prints: <events read>|<problems>. A deploy must reach the VM over SSH only."""
import json, sys
path, cid, name = sys.argv[1:4]
bad, n = set(), 0
for raw in open(path, errors="replace"):
    raw = raw.strip()
    if not raw.startswith("{"):
        continue
    try:
        ev = json.loads(raw)
    except ValueError:
        continue
    n += 1
    typ = (ev.get("Type") or "").lower()
    act = (ev.get("Action") or ev.get("status") or "").split(":")[0].strip()
    actor = ev.get("Actor") or {}
    aid = actor.get("ID") or ev.get("id") or ""
    aname = (actor.get("Attributes") or {}).get("name") or ""
    if typ == "container" and (aid == cid or aname == name):
        if act.startswith("exec_") or act in ("extract-to-dir", "archive-path", "export", "commit", "copy", "attach"):
            bad.add(f"container {act} on the sim VM")
    if typ == "image" and act in ("save", "push"):
        bad.add(f"image {act} on the laptop")
print(f"{n}|" + "; ".join(sorted(bad)))
PY
cat > "$PY_DIR/from_pins.py" <<'PY'
import re, sys
stages, bad = {}, []
for raw in open(sys.argv[1]):
    if ":" not in raw:
        continue
    path, line = raw.split(":", 1)
    toks = [t for t in line.split() if not t.startswith("--")]
    if len(toks) < 2:
        continue
    image = toks[1]
    if len(toks) >= 4 and toks[2].lower() == "as":
        stages.setdefault(path, set()).add(toks[3].lower())
    if image.lower() in stages.get(path, set()) or image == "scratch":
        continue
    if not re.search(r"@sha256:[0-9a-f]{64}$", image):
        bad.append(f"{path}: {image}")
print("; ".join(bad))
PY
cat > "$PY_DIR/ports.py" <<'PY'
import json, sys
bad, n = [], 0
for line in open(sys.argv[1]):
    if "|" not in line:
        continue
    name, data = line.rstrip("\n").split("|", 1)
    for port, binds in (json.loads(data or "{}") or {}).items():
        for b in binds or []:
            n += 1
            if b.get("HostIp") not in ("127.0.0.1", "::1"):
                bad.append(f"{name} {b.get('HostIp') or '0.0.0.0'}:{b.get('HostPort')}->{port}")
print(f"{n}|" + "; ".join(bad))
PY
cat > "$PY_DIR/listeners.py" <<'PY'
import ipaddress, sys
bad = set()
for line in open(sys.argv[1]):
    f = line.split()
    if len(f) < 4 or f[0] == "sl" or f[3] != "0A":   # 0A = LISTEN
        continue
    ip, port = f[1].split(":")
    port = int(port, 16)
    raw = bytes.fromhex(ip)
    if len(raw) == 4:
        addr = ipaddress.IPv4Address(raw[::-1])
        loop = addr.is_loopback
    else:   # four 32-bit words, each little-endian
        addr = ipaddress.IPv6Address(b"".join(raw[i:i + 4][::-1] for i in range(0, 16, 4)))
        loop = addr.is_loopback or bool(addr.ipv4_mapped and addr.ipv4_mapped.is_loopback)
    if not loop and port != 22:
        bad.add(f"{addr}:{port}")
print(" ".join(sorted(bad)))
PY

# ---------------------------------------------------------------- recording

record() {  # number name status value limit
  local n="$1" name="$2" status="$3" value="${4:-}" limit="${5:--}"
  value="$(printf '%s' "$value" | tr '\t\n' '  ')"
  printf '%s\t%s\t%s\t%s\t%s\n' "$n" "$name" "$status" "$value" "$limit" >> "$RUN_DIR/checks.tsv"
  printf '[%s] %-4s %s  (%s / limit %s)\n' "$n" "$status" "$name" "$value" "$limit"
  if [ "$status" = FAIL ]; then FAILED=1; fi
}
pass() { record "$1" "$2" PASS "${3:-}" "${4:--}"; }
fail() { record "$1" "$2" FAIL "${3:-}" "${4:--}"; }
skip() { record "$1" "$2" SKIP "${3:-}" "${4:--}"; }
addp() { if [ -n "$P" ]; then P="$P; $*"; else P="$*"; fi; }
verdict() {  # number name [value] [limit]: PASS when no problem was added since the last verdict
  if [ -z "$P" ]; then pass "$1" "$2" "${3:-}" "${4:--}"; else fail "$1" "$2" "$P${3:+ | $3}" "${4:--}"; fi
  local ok=0; [ -z "$P" ] || ok=1
  P=""
  return $ok
}
not_ready() { echo "ENVIRONMENT NOT READY: $*"; note "environment not ready: $*"; FINAL=2; exit 2; }
now() { date +%s; }

# Run a command with a time limit; output goes to a log file only (it may hold secrets until scrubbed).
run_with_timeout() {  # seconds logfile cmd...
  local secs="$1" log="$2"; shift 2
  "$@" >"$log" 2>&1 &
  local pid=$!
  ( sleep "$secs"; kill -TERM "$pid" 2>/dev/null; sleep 10; kill -KILL "$pid" 2>/dev/null ) >/dev/null 2>&1 &
  local watcher=$!
  local rc=0
  wait "$pid" || rc=$?
  pkill -P "$watcher" >/dev/null 2>&1 || true
  kill "$watcher" >/dev/null 2>&1 || true
  wait "$watcher" 2>/dev/null || true
  return "$rc"
}

# ---------------------------------------------------------------- VM helpers

vm_ssh() { local host="$1"; shift; ssh -F "$SSH_CFG" "$host" "$@"; }
vm_root() { local ct="$1"; shift; docker exec "$ct" bash -c "$*"; }

write_ssh_config() {
  cat > "$SSH_CFG" <<EOF
Host $VM1_HOST
  HostName 127.0.0.1
  Port $PORT1
Host $VM2_HOST
  HostName 127.0.0.1
  Port $PORT2
Host $VM1_HOST $VM2_HOST
  User cinipal
  IdentityFile "$KEY"
  IdentitiesOnly yes
  StrictHostKeyChecking no
  UserKnownHostsFile /dev/null
  LogLevel ERROR
  BatchMode yes
  ConnectTimeout 10
  ServerAliveInterval 15
  ServerAliveCountMax 8
EOF
  chmod 600 "$SSH_CFG"
}

remove_sims() {  # every container and volume of any run of this test (label)
  local ids
  ids="$(docker ps -aq --filter "label=$SIM_LABEL" 2>/dev/null || true)"
  if [ -n "$ids" ]; then docker rm -f $ids >/dev/null 2>&1 || true; fi
  ids="$(docker volume ls -q --filter "label=$SIM_LABEL" 2>/dev/null || true)"
  if [ -n "$ids" ]; then docker volume rm -f $ids >/dev/null 2>&1 || true; fi
}

new_vm() {  # container port "docker-volume containerd-volume"
  local ct="$1" port="$2" vols="$3" vd vc i=0
  vd="${vols%% *}"; vc="${vols##* }"
  docker volume create --label "$SIM_LABEL" "$vd" >/dev/null
  docker volume create --label "$SIM_LABEL" "$vc" >/dev/null
  docker run -d --name "$ct" --hostname cinipal-vm --privileged --init \
    -p "127.0.0.1:$port:22" -v "$vd:/var/lib/docker" -v "$vc:/var/lib/containerd" \
    --label "$SIM_LABEL" "$SIM_IMAGE" >/dev/null
  docker exec -i "$ct" bash -c 'cat > /home/cinipal/.ssh/authorized_keys \
    && chown cinipal:cinipal /home/cinipal/.ssh/authorized_keys && chmod 600 /home/cinipal/.ssh/authorized_keys' < "$KEY.pub"
  local host="$VM1_HOST"; [ "$port" = "$PORT2" ] && host="$VM2_HOST"
  while [ $i -lt 30 ]; do
    if vm_ssh "$host" true >/dev/null 2>&1; then return 0; fi
    sleep 2; i=$((i + 1))
  done
  return 1
}

check_fresh_vm() {  # number host
  local n="$1" host="$2" user ver
  user="$(vm_ssh "$host" id -un 2>/dev/null || true)"
  [ "$user" = cinipal ] || addp "SSH as cinipal failed (got '$user')"
  vm_ssh "$host" sudo -n true >/dev/null 2>&1 || addp "no passwordless sudo"
  ver="$(vm_ssh "$host" '. /etc/os-release && echo "$VERSION_ID"' 2>/dev/null || true)"
  [ "$ver" = "24.04" ] || addp "VERSION_ID is '$ver'"
  if vm_ssh "$host" 'command -v docker || command -v dockerd' >/dev/null 2>&1; then addp "Docker is already installed"; fi
  grep -Eq '^FROM ubuntu:24\.04@sha256:[0-9a-f]{64}' "$REPO/deploy/sim/Dockerfile" || addp "the sim Dockerfile is not pinned by digest"
  verdict "$n" "Fresh simulated VM ($host): Ubuntu 24.04 (digest), sshd, user cinipal with sudo, no Docker"
}

last_line_ready() {  # logfile
  local last
  last="$(grep -v '^[[:space:]]*$' "$1" | tail -n 1 || true)"
  printf '%s' "$last" | grep -qi 'ready'
}

laptop_connector_ids() {
  docker ps -q --filter label=com.docker.compose.project=cinipal \
    --filter label=com.docker.compose.service=connector --filter label=com.docker.compose.oneoff=False
}

laptop_stop_all() {  # the WHOLE laptop stack, so only the VM talks to Slack and Claude
  local ids
  TOUCHED_LAPTOP=1
  ids="$(docker ps -q --filter label=com.docker.compose.project=cinipal 2>/dev/null || true)"
  if [ -n "$ids" ]; then docker stop -t 30 $ids >/dev/null 2>&1 || true; fi
  ids="$(docker ps -q --filter label=com.docker.compose.project=cinipal 2>/dev/null || true)"
  [ -z "$ids" ]
}

vm_all_healthy() {  # container: the 4 services healthy and the connector's Socket Mode connected
  docker exec "$1" bash -c '
    for s in lgtm orders-sync standin connector; do
      id=$(docker ps -q --filter label=com.docker.compose.service=$s --filter label=com.docker.compose.oneoff=False | head -n 1)
      [ -n "$id" ] || exit 1
      h=$(docker inspect -f "{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}" "$id")
      [ "$h" = healthy ] || exit 1
    done
    curl -s --max-time 5 http://127.0.0.1:8070/healthz | grep -Eq "\"socket_mode\": ?\"connected\""' >/dev/null 2>&1
}

hook_404() {  # container -> prints the HTTP code
  docker exec "$1" curl -s -o /dev/null -w '%{http_code}' --max-time 10 -X POST \
    -H 'Content-Type: application/json' --data '{"type":"block_actions"}' \
    http://127.0.0.1:8070/test/slack-action 2>/dev/null || true
}

# ---------------------------------------------------------------- deploy windows (laptop docker events)

events_start() {  # label
  docker events --format '{{json .}}' > "$LOG_DIR/laptop-events-$1.jsonl" 2>/dev/null &
  EV_PID=$!
  sleep 1
}

events_stop() {
  if [ -n "$EV_PID" ]; then
    kill "$EV_PID" >/dev/null 2>&1 || true
    wait "$EV_PID" 2>/dev/null || true
    EV_PID=""
  fi
}

deploy_proof() {  # number container label
  local n="$1" ct="$2" label="$3" cid res bc
  cid="$(docker inspect -f '{{.Id}}' "$ct" 2>/dev/null || true)"
  res="$(py "$PY_DIR/events.py" "$LOG_DIR/laptop-events-$label.jsonl" "$cid" "$ct" 2>&1 || echo "0|events.py failed")"
  if [ -n "${res#*|}" ]; then addp "laptop docker events during the deploy: ${res#*|}"; fi
  bc="$(docker exec "$ct" docker system df --format '{{.Type}}|{{.Size}}' 2>/dev/null | sed -n 's/^Build Cache|//p' | head -n 1 || true)"
  if [ -z "$bc" ] || printf '%s' "$bc" | grep -Eq '^0(\.0+)?B$'; then addp "the VM has no build cache ('$bc'): the images were not built on the VM"; fi
  verdict "$n" "The deploy ($label) reached the VM over SSH only (no docker exec/cp/save/export) and built on the VM" \
    "${res%%|*} laptop events; build cache $bc" || true
}

# ---------------------------------------------------------------- steps

do_deploy() {  # number host container label limit
  local n="$1" host="$2" ct="$3" label="$4" limit="$5" t0 rc=0 secs
  TOUCHED_LAPTOP=1
  events_start "$label"
  t0=$(now)
  run_with_timeout $((limit + 600)) "$LOG_DIR/deploy-$label.log" make -C "$REPO" deploy HOST="$host" SSH_CONFIG="$SSH_CFG" || rc=$?
  secs=$(( $(now) - t0 ))
  events_stop
  [ "$rc" = 0 ] || addp "make deploy exit $rc (see logs/deploy-$label.log)"
  if grep -Eq "Nothing to be done for .deploy|deploy.* is up to date|No rule to make target .deploy" "$LOG_DIR/deploy-$label.log"; then
    addp "there is no deploy rule: make treats the deploy/ folder as the target (declare .PHONY: deploy)"
  elif [ "$rc" = 0 ] && ! last_line_ready "$LOG_DIR/deploy-$label.log"; then
    addp "the last output line does not say ready"
  fi
  [ "$secs" -le "$limit" ] || addp "took $secs s"
  if [ "$rc" = 0 ] && ! vm_root "$ct" 'command -v docker >/dev/null && docker info --format "{{.ServerVersion}}" >/dev/null' 2>/dev/null; then
    addp "Docker is not installed and running on the VM"
  fi
  verdict "$n" "make deploy HOST=$host ($label): Docker installed, code and .env copied, built, up, prints ready" "${secs} s" "$limit"
}

tree_check() {  # number container label
  local n="$1" ct="$2" label="$3" res got head
  head="$(git -C "$REPO" rev-parse HEAD)"
  got="$(vm_root "$ct" "cat $VM_CODE/DEPLOYED_COMMIT" 2>/dev/null | tr -d '[:space:]' || true)"
  [ "$got" = "$head" ] || addp "DEPLOYED_COMMIT is '${got:-missing}', local HEAD is $head"
  vm_root "$ct" "cd $VM_CODE && find . -path ./e2e/runs -prune -o -type f -print0 | xargs -0 -r sha256sum" \
    > "$LOG_DIR/tree-files-$label.txt" 2>/dev/null || addp "could not list the files on the VM"
  vm_root "$ct" "cd $VM_CODE && find . -path ./e2e/runs -prune -o -type l -print" \
    > "$LOG_DIR/tree-links-$label.txt" 2>/dev/null || true
  res="$(py "$PY_DIR/tree.py" "$HEAD_TAR" "$LOG_DIR/tree-files-$label.txt" "$LOG_DIR/tree-links-$label.txt" 2>&1 || echo "0|tree.py failed")"
  if [ -n "${res#*|}" ]; then addp "the VM tree differs from git archive HEAD: ${res#*|}"; fi
  verdict "$n" "DEPLOYED_COMMIT is HEAD and the VM tree equals git archive HEAD (beside: $RUNTIME_EXTRA)" \
    "${res%%|*} files, $head" || true
}

scan_image() {  # container image shaped(0/1) -> adds problems
  local ct="$1" img="$2" shaped="$3" re="" res
  [ "$shaped" = 1 ] && re="$SHAPE_RE"
  res="$(docker exec "$ct" docker save "$img" 2>/dev/null | py "$PY_DIR/scan.py" tar "$TOKENS" "$re" 2>&1 || true)"
  printf '%s %s\n' "$img" "$res" >> "$LOG_DIR/token-scan-$ct.txt"
  case "$res" in
    *error=*) addp "$img: the layers could not be read ($res)" ;;
    *" exact=0 shaped=0"*) case "$res" in members=0*) addp "$img: docker save gave nothing" ;; esac ;;
    *) addp "$img: token found in the image ($res)" ;;
  esac
  res="$(docker exec "$ct" docker image inspect --format '{{json .Config.Env}}' "$img" 2>/dev/null \
         | py "$PY_DIR/scan.py" raw "$TOKENS" "$SHAPE_RE" 2>&1 || true)"
  case "$res" in *" exact=0 shaped=0"*) ;; *) addp "$img: image Env holds a token ($res)" ;; esac
}

vm_checks() {  # container prefix label
  local ct="$1" pre="$2" label="$3" mode images lgtm_ref running want ver_out agent_img img c names froms ports tcp pol code s

  # 3a: commit and file tree.
  tree_check "${pre}3a" "$ct" "$label"

  # 3b: .env mode 600, owned by cinipal.
  mode="$(vm_root "$ct" "stat -c '%a %U' $VM_CODE/.env" 2>/dev/null || true)"
  [ "$mode" = "600 cinipal" ] || addp ".env is '${mode:-missing}'"
  vm_root "$ct" "id -nG cinipal" 2>/dev/null | tr ' ' '\n' | grep -qx docker || addp "user cinipal is not in the docker group"
  verdict "${pre}3b" ".env on the VM has mode 600 and belongs to cinipal; cinipal is in the docker group" "$mode" || true

  # 3c: pins (otel-lgtm digest, Claude Code version, base images).
  # `config --images` only: plain `docker compose config` would print the .env values.
  images="$(vm_root "$ct" "cd $VM_CODE && docker compose --profile build --profile test config --images" 2>/dev/null | sort -u || true)"
  printf '%s\n' "$images" > "$LOG_DIR/images-$label.txt"
  lgtm_ref="$(printf '%s\n' "$images" | grep -E '(^|/)otel-lgtm' | head -n 1 || true)"
  if ! printf '%s' "$lgtm_ref" | grep -Eq '@sha256:[0-9a-f]{64}$'; then addp "otel-lgtm image '$lgtm_ref' is not pinned by digest"; fi
  running="$(vm_root "$ct" 'id=$(docker ps -q --filter label=com.docker.compose.service=lgtm | head -n 1); [ -n "$id" ] && docker inspect -f "{{.Config.Image}}" "$id"' 2>/dev/null || true)"
  [ -n "$lgtm_ref" ] && [ "$running" = "$lgtm_ref" ] || addp "the running lgtm container uses '$running'"
  want="$(vm_root "$ct" "sed -n 's/^ARG CLAUDE_CODE_VERSION=\([0-9][0-9.]*\).*/\1/p' $VM_CODE/agent/Dockerfile | head -n 1" 2>/dev/null || true)"
  agent_img="$(printf '%s\n' "$images" | grep -E 'cinipal-agent' | head -n 1 || true)"
  agent_img="${agent_img:-cinipal-agent:latest}"
  if [ -z "$want" ]; then
    addp "agent/Dockerfile has no ARG CLAUDE_CODE_VERSION=<x.y.z>"
  else
    ver_out="$(vm_root "$ct" "docker run --rm --entrypoint claude $agent_img --version" 2>/dev/null | head -n 1 || true)"
    case "$ver_out" in *"$want"*) ;; *) addp "claude --version in $agent_img is '$ver_out', want $want" ;; esac
  fi
  froms="$(vm_root "$ct" "cd $VM_CODE && grep -H -i -E '^[[:space:]]*FROM[[:space:]]' \$(find connector standin demo agent -type f -name 'Dockerfile*' ! -name '*.dockerignore')" 2>/dev/null || true)"
  printf '%s\n' "$froms" > "$LOG_DIR/from-lines-$label.txt"
  c="$(py "$PY_DIR/from_pins.py" "$LOG_DIR/from-lines-$label.txt" 2>&1 || true)"
  [ -n "$froms" ] || addp "no FROM lines found in the deployed Dockerfiles"
  [ -z "$c" ] || addp "base images not pinned by digest: $c"
  verdict "${pre}3c" "Images match the pins: otel-lgtm by digest, Claude Code version, base images by digest" "claude $want" || true

  # 3d: the 5 cinipal images exist; no token in any layer or image Env.
  : > "$LOG_DIR/token-scan-$ct.txt"
  names="$(vm_root "$ct" "docker image ls --format '{{.Repository}}:{{.Tag}}'" 2>/dev/null | grep -v '<none>' | sort -u || true)"
  for s in $CINIPAL_IMAGES; do
    printf '%s\n' "$names" | grep -Eq "(^|/)cinipal-$s:" || addp "image cinipal-$s is missing on the VM"
  done
  names="$( (printf '%s\n' "$names" | grep -E '(^|/)cinipal-'; printf '%s\n' "$lgtm_ref") | grep -v '^[[:space:]]*$' | sort -u || true)"
  for img in $names; do
    case "$img" in
      *cinipal-*) scan_image "$ct" "$img" 1 ;;
      *) scan_image "$ct" "$img" 0 ;;
    esac
  done
  verdict "${pre}3d" "The 5 cinipal images are on the VM; no token in any decompressed layer or image Env" \
    "$(printf '%s\n' "$names" | grep -c . || true) images" || true

  # 3e: every published port on 127.0.0.1.
  ports="$(vm_root "$ct" 'ids=$(docker ps -q); [ -n "$ids" ] && docker inspect --format "{{.Name}}|{{json .NetworkSettings.Ports}}" $ids' 2>/dev/null || true)"
  printf '%s\n' "$ports" > "$LOG_DIR/ports-$label.txt"
  c="$(py "$PY_DIR/ports.py" "$LOG_DIR/ports-$label.txt" 2>&1 || echo "0|python error")"
  if [ -n "${c#*|}" ]; then addp "published outside 127.0.0.1: ${c#*|}"; fi
  [ "${c%%|*}" != 0 ] || addp "no published port found"
  verdict "${pre}3e" "Every published port is on 127.0.0.1" "${c%%|*} mappings" || true

  # 3f: listeners outside 127.0.0.1: only :22.
  docker exec "$ct" cat /proc/net/tcp /proc/net/tcp6 > "$LOG_DIR/tcp-$label.txt" 2>/dev/null || addp "could not read /proc/net/tcp"
  tcp="$(py "$PY_DIR/listeners.py" "$LOG_DIR/tcp-$label.txt" 2>&1 || echo "python error")"
  [ -z "$tcp" ] || addp "ports listening outside 127.0.0.1: $tcp"
  verdict "${pre}3f" "Only SSH (:22) listens outside 127.0.0.1 on the VM" || true

  # 3g: restart policy.
  pol="$(vm_root "$ct" 'for id in $(docker ps -q --filter label=com.docker.compose.oneoff=False); do docker inspect -f "{{index .Config.Labels \"com.docker.compose.service\"}} {{.HostConfig.RestartPolicy.Name}}" "$id"; done' 2>/dev/null || true)"
  printf '%s\n' "$pol" > "$LOG_DIR/restart-$label.txt"
  for s in lgtm orders-sync standin connector; do
    printf '%s\n' "$pol" | grep -q "^$s " || addp "$s is not running"
  done
  c="$(printf '%s\n' "$pol" | awk 'NF >= 1 && $2 != "unless-stopped" {print $1 "=" $2}' | tr '\n' ' ')"
  [ -z "$c" ] || addp "restart policy not unless-stopped: $c"
  verdict "${pre}3g" "Every long-running container has restart: unless-stopped" || true

  # 3h: the test hook is off after a plain start.
  code="$(hook_404 "$ct")"
  [ "$code" = 404 ] || addp "POST /test/slack-action gave '$code'"
  verdict "${pre}3h" "The test hook returns 404 after the deploy (plain start)" "HTTP $code" || true
}

happy_on() {  # number container label
  local n="$1" ct="$2" label="$3" t0 rc=0 secs
  laptop_stop_all || addp "the laptop stack still runs after docker stop"
  t0=$(now)
  run_with_timeout "$LIMIT_HAPPY" "$LOG_DIR/happy-$label.log" docker exec -u cinipal "$ct" bash -lc "$HAPPY_CMD" || rc=$?
  secs=$(( $(now) - t0 ))
  mkdir -p "$RUN_DIR/vm-runs-$label"
  docker cp "$ct:$VM_CODE/e2e/runs/." "$RUN_DIR/vm-runs-$label/" >/dev/null 2>&1 || true
  [ "$rc" = 0 ] || addp "make e2e-strict exit $rc (see logs/happy-$label.log)"
  verdict "$n" "Strict happy path on the VM ($label), whole laptop stack stopped: make e2e-strict AGENT=real CLICK=inject" \
    "${secs} s" "$LIMIT_HAPPY"
}

make_up_404() {  # number container label
  local n="$1" ct="$2" label="$3" rc=0 code
  run_with_timeout 900 "$LOG_DIR/make-up-$label.log" docker exec -u cinipal "$ct" bash -lc "cd $VM_CODE && make up" || rc=$?
  [ "$rc" = 0 ] || addp "make up exit $rc"
  code="$(hook_404 "$ct")"
  [ "$code" = 404 ] || addp "POST /test/slack-action gave '$code'"
  verdict "$n" "After a plain make up on the VM the test hook returns 404 again" "HTTP $code" || true
}

laptop_healthy() {  # timeout
  local deadline=$(( $(now) + $1 )) s id h ok
  while [ "$(now)" -lt "$deadline" ]; do
    ok=1
    for s in lgtm orders-sync standin connector; do
      id="$(docker ps -q --filter label=com.docker.compose.project=cinipal --filter label=com.docker.compose.service=$s \
            --filter label=com.docker.compose.oneoff=False | head -n 1)"
      if [ -z "$id" ]; then ok=0; break; fi
      h="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$id" 2>/dev/null || true)"
      if [ "$h" != healthy ]; then ok=0; break; fi
    done
    if [ "$ok" = 1 ] && curl -s --max-time 5 http://127.0.0.1:8070/healthz | grep -Eq '"socket_mode": ?"connected"'; then
      return 0
    fi
    sleep 5
  done
  return 1
}

# ---------------------------------------------------------------- teardown and evidence

teardown() {
  echo "Teardown: remove the simulated VMs and their volumes, start the laptop stack again"
  P=""
  events_stop
  remove_sims
  if [ -n "$(docker ps -aq --filter "label=$SIM_LABEL" 2>/dev/null || true)" ]; then addp "a sim VM container is still there"; fi
  if [ -n "$(docker volume ls -q --filter "label=$SIM_LABEL" 2>/dev/null || true)" ]; then addp "a sim VM volume is still there"; fi
  if [ "$TOUCHED_LAPTOP" = 1 ]; then
    local t0 rc=0
    t0=$(now)
    run_with_timeout 1200 "$LOG_DIR/teardown-make-up.log" make -C "$REPO" up || rc=$?
    [ "$rc" = 0 ] || addp "make up on the laptop exit $rc"
    if ! laptop_healthy 240; then addp "the laptop stack is not healthy (4 services healthy, connector connected)"; fi
    verdict 8 "Teardown: sim VMs removed; the whole laptop stack runs again and is healthy" "$(( $(now) - t0 )) s" || true
  else
    verdict 8 "Teardown: sim VMs removed (the laptop stack was not touched)" || true
  fi
}

write_summary() {  # outcome
  py - "$REPO" "$RUN_DIR" "$1" "$T_START" <<'PY' || echo "could not write the summary"
import json, os, sys, time
sys.path.insert(0, os.path.join(sys.argv[1], "e2e"))
from lib.config import load_dotenv, redact
load_dotenv()
run, outcome, t_start = sys.argv[2], sys.argv[3], int(sys.argv[4])
rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(run, "checks.tsv")) if l.strip()]
notes = [l.strip() for l in open(os.path.join(run, "notes.txt")) if l.strip()]
lines = [f"# e2e run {os.path.basename(run)}", "", f"Outcome: **{outcome}**", "",
         f"Total time: {int(time.time()) - t_start} s", "",
         "| # | Check | Status | Value | Limit |", "|---|---|---|---|---|"]
for r in rows:
    r = (r + ["", "", "", "", ""])[:5]
    lines.append("| " + " | ".join(x.replace("|", "/") for x in r) + " |")
if notes:
    lines += ["", "Notes:", ""] + [f"- {n}" for n in notes]
with open(os.path.join(run, "summary.md"), "w") as f:
    f.write(redact("\n".join(lines)) + "\n")
with open(os.path.join(run, "result.json"), "w") as f:
    f.write(redact(json.dumps({"outcome": outcome, "checks": [dict(zip(["number", "name", "status", "value", "limit"], r))
                                                              for r in rows], "notes": notes}, indent=2)) + "\n")
# Scrub every text file of the evidence folder in place.
for root, _, files in os.walk(run):
    for name in files:
        p = os.path.join(root, name)
        try:
            text = open(p, encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        clean = redact(text)
        if clean != text:
            open(p, "w", encoding="utf-8").write(clean)
print(f"Evidence: {run}")
PY
}

on_exit() {
  local rc=$?
  set +e
  trap - EXIT
  teardown
  rm -f "$TOKENS" "$KEY" "$KEY.pub" "$HEAD_TAR"
  if [ "$FINAL" = 0 ] && { [ "$FAILED" != 0 ] || [ "$rc" != 0 ]; }; then FINAL=1; fi
  local outcome=pass
  [ "$FINAL" = 1 ] && outcome=fail
  [ "$FINAL" = 2 ] && outcome="environment not ready"
  write_summary "$outcome"
  [ "$FINAL" = 0 ] && echo "ALL DEPLOY CHECKS PASSED"
  exit "$FINAL"
}
trap on_exit EXIT
trap 'echo "interrupted"; exit 130' INT TERM

# ---------------------------------------------------------------- environment (exit 2)

for tool in docker ssh ssh-keygen scp tar gzip git python3 shasum curl make od; do
  command -v "$tool" >/dev/null 2>&1 || not_ready "$tool is not installed on the host"
done
docker info >/dev/null 2>&1 || not_ready "the Docker daemon is not reachable"
mem="$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)"
[ "$mem" -ge "$MIN_MEM_BYTES" ] 2>/dev/null || not_ready "Docker has $mem bytes of memory, want 7 GiB or more"
[ -f "$REPO/.env" ] || not_ready ".env is missing"
for k in SLACK_BOT_TOKEN SLACK_APP_TOKEN STANDIN_SLACK_BOT_TOKEN CLAUDE_CODE_OAUTH_TOKEN SLACK_TEAM_DOMAIN; do
  grep -Eq "^${k}=.+" "$REPO/.env" || not_ready "$k is empty in .env"
done
git -C "$REPO" rev-parse HEAD >/dev/null 2>&1 || not_ready "no git HEAD"
dirty="$(git -C "$REPO" status --porcelain | grep -c . || true)"
[ "$dirty" = 0 ] || note "$dirty uncommitted changes are not deployed (the deploy copies git archive HEAD)"
git -C "$REPO" archive --format=tar HEAD > "$HEAD_TAR" || not_ready "git archive HEAD failed"
ntok="$(py "$PY_DIR/tokens.py" "$REPO" "$TOKENS" 2>/dev/null || echo 0)"
[ "$ntok" -ge 1 ] 2>/dev/null || not_ready "no token values in .env"
chmod 600 "$TOKENS"

rm -f "$KEY" "$KEY.pub"
ssh-keygen -q -t ed25519 -N '' -C "cinipal-deploy-sim-$STAMP" -f "$KEY" >/dev/null
write_ssh_config
remove_sims
docker build -q -t "$SIM_IMAGE" "$REPO/deploy/sim" > "$LOG_DIR/sim-build.log" 2>&1 || not_ready "the sim VM image does not build"
note "sim containers this run: $VM1_CT ($VM1_HOST), $VM2_CT ($VM2_HOST)"

# ---------------------------------------------------------------- 1 to 6 on VM 1

echo "Step: fresh simulated VM ($VM1_HOST)"
new_vm "$VM1_CT" "$PORT1" "$VM1_VOLS" || not_ready "the sim VM does not start or SSH does not answer"
free_kb="$(docker exec "$VM1_CT" df -Pk /var/lib/docker 2>/dev/null | awk 'NR==2 {print $4}' || true)"
[ "$free_kb" -ge "$MIN_FREE_KB" ] 2>/dev/null || not_ready "only $free_kb KB free for Docker, want 20 GB or more"
gate=0
check_fresh_vm 1 "$VM1_HOST" || gate=1

if [ "$gate" = 0 ]; then
  echo "Step: make deploy (fresh)"
  if do_deploy 2 "$VM1_HOST" "$VM1_CT" fresh "$LIMIT_FRESH"; then
    deploy_proof 2p "$VM1_CT" fresh
  else
    gate=1
    skip 2p "Deploy proof (SSH only, built on the VM)" "the deploy failed"
  fi
else
  skip 2 "make deploy (fresh)" "the fresh VM check failed"
fi

if [ "$gate" = 0 ]; then
  vm_checks "$VM1_CT" "" vm1

  ids="$(laptop_connector_ids || true)"
  [ -z "$ids" ] || addp "the laptop connector still runs"
  verdict 4a "make deploy stopped the laptop connector (one Socket Mode connection only)" || true
  happy_on 4b "$VM1_CT" vm1-first || true
  make_up_404 4c "$VM1_CT" vm1 || true

  echo "Step: reboot of the VM"
  t0=$(now)
  docker restart -t 60 "$VM1_CT" >/dev/null 2>&1 || addp "docker restart failed"
  healthy=0
  while [ $(( $(now) - t0 )) -lt "$LIMIT_REBOOT" ]; do
    if vm_all_healthy "$VM1_CT"; then healthy=1; break; fi
    sleep 5
  done
  [ "$healthy" = 1 ] || addp "not all 4 services healthy with Socket Mode connected"
  if verdict 5a "After a reboot every service comes back healthy by itself" "$(( $(now) - t0 )) s" "$LIMIT_REBOOT"; then
    happy_on 5b "$VM1_CT" vm1-after-reboot || true
  else
    skip 5b "Strict happy path after the reboot" "the services did not come back"
  fi

  echo "Step: second make deploy (update)"
  if do_deploy 6 "$VM1_HOST" "$VM1_CT" update "$LIMIT_UPDATE"; then
    deploy_proof 6p "$VM1_CT" update
  else
    skip 6p "Deploy proof (SSH only, built on the VM)" "the update deploy failed"
  fi
  tree_check 6a "$VM1_CT" vm1-update
  code="$(hook_404 "$VM1_CT")"
  [ "$code" = 404 ] || addp "the test hook gave '$code' after the update"
  verdict 6b "After the update the test hook returns 404" "HTTP $code" || true
else
  for n in 3 4 5 6; do skip "$n" "Checks on the deployed VM" "the deploy failed"; done
fi

# ---------------------------------------------------------------- 7: the bundle path on VM 2

echo "Step: bundle path on a second fresh VM ($VM2_HOST)"
docker stop -t 60 "$VM1_CT" >/dev/null 2>&1 || true
gate=0
new_vm "$VM2_CT" "$PORT2" "$VM2_VOLS" || { addp "the sim VM 2 does not start or SSH does not answer"; verdict 7a "Fresh VM 2" || true; gate=1; }
if [ "$gate" = 0 ]; then
  check_fresh_vm 7a "$VM2_HOST" || gate=1
fi

rm -f "$REPO/dist/cinipal-bundle.tar.gz"
rc=0
run_with_timeout 600 "$LOG_DIR/make-bundle.log" make -C "$REPO" bundle || rc=$?
BUNDLE="$REPO/dist/cinipal-bundle.tar.gz"
if [ "$rc" != 0 ]; then
  addp "make bundle exit $rc (see logs/make-bundle.log)"
elif [ ! -f "$BUNDLE" ]; then
  addp "dist/cinipal-bundle.tar.gz was not written"
else
  tar -tzf "$BUNDLE" > "$LOG_DIR/bundle-list.txt" 2>/dev/null || addp "the bundle is not a tar.gz"
  c="$(grep -E '(^|/)\.env($|\.)' "$LOG_DIR/bundle-list.txt" | grep -v '\.env\.example$' || true)"
  [ -z "$c" ] || addp "the bundle holds $c"
  grep -Eq '(^|/)deploy/setup-vm\.sh$' "$LOG_DIR/bundle-list.txt" || addp "the bundle has no deploy/setup-vm.sh"
  c="$(gzip -dc "$BUNDLE" | py "$PY_DIR/scan.py" tar "$TOKENS" "$SHAPE_RE" 2>&1 || true)"
  case "$c" in *" exact=0 shaped=0"*) ;; *) addp "token check of the bundle: $c" ;; esac
fi
verdict 7b "make bundle writes dist/cinipal-bundle.tar.gz with setup-vm.sh, no .env and no token" || gate=1

if [ "$gate" = 0 ]; then
  events_start vm2-setup
  t0=$(now)
  rc=0
  scp -F "$SSH_CFG" -q "$BUNDLE" "$VM2_HOST:cinipal-bundle.tar.gz" || rc=$?
  scp -F "$SSH_CFG" -q "$REPO/.env" "$VM2_HOST:.env.upload" || rc=$?
  [ "$rc" = 0 ] || addp "scp to VM 2 failed"
  run_with_timeout "$LIMIT_SETUP" "$LOG_DIR/setup-vm.log" ssh -F "$SSH_CFG" "$VM2_HOST" 'set -e
    chmod 600 ~/.env.upload
    rm -rf ~/bundle ~/cinipal; mkdir ~/bundle
    tar -xzf ~/cinipal-bundle.tar.gz -C ~/bundle
    s=$(find ~/bundle -path "*/deploy/setup-vm.sh" -type f | head -n 1); [ -n "$s" ]
    d=$(dirname "$(dirname "$s")"); mv "$d" ~/cinipal
    mv ~/.env.upload ~/cinipal/.env; chmod 600 ~/cinipal/.env
    rm -f ~/cinipal-bundle.tar.gz; rmdir ~/bundle 2>/dev/null || true
    cd ~/cinipal && ./deploy/setup-vm.sh' || rc=$?
  secs=$(( $(now) - t0 ))
  events_stop
  [ "$rc" = 0 ] || addp "setup-vm.sh over SSH exit $rc (see logs/setup-vm.log)"
  if [ "$rc" = 0 ] && ! last_line_ready "$LOG_DIR/setup-vm.log"; then addp "the last output line does not say ready"; fi
  if [ "$rc" = 0 ] && ! vm_all_healthy "$VM2_CT"; then addp "not all 4 services healthy with Socket Mode connected"; fi
  if verdict 7c "Bundle + .env copied, ./deploy/setup-vm.sh over SSH prints ready; healthy" "${secs} s" "$LIMIT_SETUP"; then
    deploy_proof 7p "$VM2_CT" vm2-setup
    vm_checks "$VM2_CT" "7-" vm2
    ids="$(laptop_connector_ids || true)"
    [ -z "$ids" ] || addp "the laptop connector runs"
    [ "$(docker inspect -f '{{.State.Running}}' "$VM1_CT" 2>/dev/null || echo false)" = false ] || addp "VM 1 still runs"
    verdict 7d "Only VM 2's connector can connect (laptop connector stopped, VM 1 stopped)" || true
    happy_on 7e "$VM2_CT" vm2-bundle || true
  else
    skip 7e "Strict happy path on VM 2" "setup-vm.sh failed"
  fi
else
  skip 7c "setup-vm.sh on VM 2" "an earlier step of the bundle path failed"
fi

echo "Done with the checks; teardown follows."
