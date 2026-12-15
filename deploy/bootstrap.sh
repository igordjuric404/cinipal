#!/usr/bin/env bash
# Install what Cinipal needs on an Ubuntu 24.04 VM. Run as root:
#   sudo bash deploy/bootstrap.sh [<user>]
# - Docker Engine, the compose and buildx plugins (Docker's official apt repo),
#   make, curl and ca-certificates;
# - <user> (default: the sudo user, else cinipal) joins the docker group;
# - Docker starts now and at boot (systemd). Without systemd (the simulated VM)
#   it falls back to `service docker start`; the sim's boot script starts dockerd itself.
# Safe to run again: it skips what is already there.
set -euo pipefail

log() { printf '%s bootstrap: %s\n' "$(date -u +%H:%M:%S)" "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run me as root (sudo bash deploy/bootstrap.sh)"
TARGET_USER="${1:-${SUDO_USER:-cinipal}}"
export DEBIAN_FRONTEND=noninteractive

have_all() {
  command -v docker >/dev/null 2>&1 && command -v dockerd >/dev/null 2>&1 \
    && docker compose version >/dev/null 2>&1 && docker buildx version >/dev/null 2>&1 \
    && command -v make >/dev/null 2>&1 && command -v curl >/dev/null 2>&1 \
    && [ -f /etc/ssl/certs/ca-certificates.crt ]
}

apt_get() {  # apt-get with a few retries (a fresh VM may still run its own apt jobs)
  local i
  for i in 1 2 3 4 5; do
    if apt-get -o DPkg::Lock::Timeout=120 "$@"; then return 0; fi
    log "apt-get $1 failed (try $i of 5); waiting"
    sleep $((i * 5))
  done
  return 1
}

# ---------------------------------------------------------------- 1. packages
if have_all; then
  log "Docker, compose, buildx, make and curl are already installed"
else
  [ -r /etc/os-release ] || die "no /etc/os-release: not Ubuntu?"
  . /etc/os-release
  [ "${ID:-}" = ubuntu ] || log "warning: this is ${ID:-unknown}, not Ubuntu; trying anyway"
  CODENAME="${UBUNTU_CODENAME:-${VERSION_CODENAME:-noble}}"

  log "installing ca-certificates, curl, make"
  apt_get update -q
  apt_get install -y -q --no-install-recommends ca-certificates curl make

  log "adding Docker's apt repo (download.docker.com, $CODENAME)"
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL --retry 5 https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu %s stable\n' \
    "$(dpkg --print-architecture)" "$CODENAME" > /etc/apt/sources.list.d/docker.list

  log "installing docker-ce, containerd.io, docker-buildx-plugin, docker-compose-plugin"
  apt_get update -q
  apt_get install -y -q --no-install-recommends \
    docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  have_all || die "the install finished, but docker, compose, buildx, make or curl is still missing"
fi

# ---------------------------------------------------------------- 2. firewall backend
# Docker needs iptables. Some kernels (nested VMs, old hosts) lack nf_tables:
# then use the legacy backend, which Ubuntu ships beside it.
if ! iptables -t nat -S >/dev/null 2>&1; then
  if command -v iptables-legacy >/dev/null 2>&1 && iptables-legacy -t nat -S >/dev/null 2>&1; then
    log "iptables (nf_tables) does not work here; switching to iptables-legacy"
    update-alternatives --set iptables /usr/sbin/iptables-legacy >/dev/null
    update-alternatives --set ip6tables /usr/sbin/ip6tables-legacy >/dev/null 2>&1 || true
  else
    log "warning: iptables does not work; Docker networking may fail"
  fi
fi

# ---------------------------------------------------------------- 3. docker group
getent group docker >/dev/null 2>&1 || groupadd docker
if id "$TARGET_USER" >/dev/null 2>&1; then
  if id -nG "$TARGET_USER" | tr ' ' '\n' | grep -qx docker; then
    log "user $TARGET_USER is already in the docker group"
  else
    usermod -aG docker "$TARGET_USER"
    log "added user $TARGET_USER to the docker group"
  fi
else
  log "warning: user $TARGET_USER does not exist; no docker group change"
fi

# ---------------------------------------------------------------- 4. start Docker (now and at boot)
docker_up() { docker info >/dev/null 2>&1; }
wait_docker() {  # seconds
  local i=0
  while [ "$i" -lt "$1" ]; do
    docker_up && return 0
    sleep 1; i=$((i + 1))
  done
  return 1
}

if [ -d /run/systemd/system ] && command -v systemctl >/dev/null 2>&1; then
  log "systemd: enable and start containerd and docker"
  systemctl enable --now containerd.service >/dev/null 2>&1 || true
  systemctl enable --now docker.service docker.socket >/dev/null 2>&1 || systemctl enable --now docker.service
else
  log "no systemd: service docker start"
  docker_up || service docker start || true
fi

if ! wait_docker 60; then
  log "Docker does not answer after 60 s; starting dockerd directly"
  (nohup dockerd >/var/log/dockerd.log 2>&1 &)
  wait_docker 60 || die "Docker does not start (see /var/log/dockerd.log or journalctl -u docker)"
fi
log "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null || echo '?') runs; $(docker compose version --short 2>/dev/null || echo '?') compose"
