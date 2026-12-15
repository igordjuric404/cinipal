# Simulated VM for the deploy test (e2e/deploy_check.sh). Owned by the test. LOCKED.
# Ubuntu 24.04 pinned by digest, sshd, sudo, curl, CA certificates, and a user
# `cinipal` with passwordless sudo. No Docker: the deploy under test installs it.
# Run it privileged, with /var/lib/docker on a named volume (see deploy_check.sh).
FROM ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
 && apt-get install -y --no-install-recommends openssh-server sudo curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# A real VM has no policy-rc.d, so apt starts services after an install. Remove the
# image's block, after our own install, so the sim behaves the same way.
RUN rm -f /usr/sbin/policy-rc.d \
 && useradd --create-home --shell /bin/bash cinipal \
 && echo 'cinipal ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/cinipal \
 && chmod 440 /etc/sudoers.d/cinipal \
 && install -d -m 700 -o cinipal -g cinipal /home/cinipal/.ssh \
 && mkdir -p /run/sshd \
 && printf '%s\n' 'PasswordAuthentication no' 'KbdInteractiveAuthentication no' \
      'PermitRootLogin no' 'PubkeyAuthentication yes' > /etc/ssh/sshd_config.d/10-sim.conf

COPY entrypoint.sh /usr/local/sbin/sim-entrypoint
RUN chmod 755 /usr/local/sbin/sim-entrypoint

EXPOSE 22
STOPSIGNAL SIGTERM
ENTRYPOINT ["/usr/local/sbin/sim-entrypoint"]
