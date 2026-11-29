#!/bin/bash
# Boot script of the simulated VM. LOCKED. It stands in for systemd at boot:
#  1. cgroup v2 nesting (the same steps as the docker:dind image), so a dockerd
#     installed later can create cgroups;
#  2. clear /run state, as a reboot of a real VM would (here /run is not a tmpfs);
#  3. start sshd;
#  4. start dockerd if the deploy has installed it (after a "reboot");
#  5. wait forever. On SIGTERM it stops dockerd and sshd.
set -u

if [ -f /sys/fs/cgroup/cgroup.controllers ]; then
  mkdir -p /sys/fs/cgroup/init
  xargs -rn1 < /sys/fs/cgroup/cgroup.procs > /sys/fs/cgroup/init/cgroup.procs 2>/dev/null || :
  sed -e 's/ / +/g' -e 's/^/+/' < /sys/fs/cgroup/cgroup.controllers \
    > /sys/fs/cgroup/cgroup.subtree_control 2>/dev/null || :
fi

rm -rf /run/docker /run/containerd /run/docker.pid /run/docker.sock /var/run/docker.pid 2>/dev/null || :

mkdir -p /run/sshd
ssh-keygen -A >/dev/null 2>&1
/usr/sbin/sshd

if command -v dockerd >/dev/null 2>&1; then
  service docker start >/var/log/sim-docker-start.log 2>&1 \
    || (nohup dockerd >/var/log/dockerd.log 2>&1 &)
fi

stop_all() {
  if command -v dockerd >/dev/null 2>&1; then
    service docker stop >/dev/null 2>&1 || pkill -TERM dockerd 2>/dev/null || :
  fi
  pkill -TERM sshd 2>/dev/null || :
  exit 0
}
trap stop_all TERM INT

echo "sim-vm: booted"
while :; do
  sleep 3600 &
  wait $!
done
