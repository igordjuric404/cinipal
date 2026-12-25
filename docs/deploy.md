# Deploy to a VM

Morning steps for a real VM. Each step is one command.

## What you need

- A VM: Ubuntu 24.04, 4 vCPU, 8 GB RAM, 30 GB disk. Not on a Tenderly account.
- SSH to the VM as a user with passwordless sudo. Cloud images have one (often `ubuntu`).
- Only port 22 open in the VM's firewall. Cinipal needs no open port: Slack uses an outgoing connection.
- On the laptop: `.env` filled in, and your work committed. Only `git HEAD` is deployed.

## Way 1: one command from the laptop

1. Add an SSH alias to `~/.ssh/config`:

   ```
   Host cinipal-vm
     HostName <VM IP address>
     User ubuntu
     IdentityFile ~/.ssh/<your key>
   ```

2. Check the alias: `ssh cinipal-vm true`
3. Deploy: `make deploy HOST=cinipal-vm`
   - It stops the laptop connector first.
   - It copies `git archive HEAD` to `~/cinipal` on the VM, and `.env` with mode 600.
   - It installs Docker, builds the images on the VM, starts everything and waits for health.
   - The last line says `ready`.
4. Test on the VM: `make e2e-remote HOST=cinipal-vm`
   - It runs the strict happy path there (real Claude, about 2 minutes).
   - Then it puts the VM back to the normal settings (test hooks off, you are invited).

Measured on the simulated VM (arm64, Docker Desktop, 29 Nov, last full test): a fresh VM
to `ready` in 128 s, the bundle path in 140 s, an update with no image change in 11 s, back
to healthy after a reboot in 14 s. A real amd64 VM builds its own images and downloads over 1 GB,
so the first deploy may take a few minutes more. An update that changes code rebuilds
only the changed images.

## Way 2: on the VM, with the bundle

1. On the laptop: `make bundle`. It writes `dist/cinipal-bundle.tar.gz` (the code, `DEPLOYED_COMMIT`, no `.env`).
2. Copy the bundle: `scp dist/cinipal-bundle.tar.gz cinipal-vm:`
3. Copy `.env`: `scp .env cinipal-vm:cinipal.env`
4. Stop the laptop connector: `docker compose stop connector`
5. Log in: `ssh cinipal-vm`
6. Unpack (it makes `~/cinipal`): `tar -xzf cinipal-bundle.tar.gz`
7. Put `.env` in place: `mv ~/cinipal.env ~/cinipal/.env`
8. Set up and start: `cd ~/cinipal && ./deploy/setup-vm.sh`. The last line says `ready`.

Use Way 1 for updates. Way 2 unpacks over old files and does not remove them.

## Updates

1. Commit your change on the laptop.
2. Run `make deploy HOST=cinipal-vm` again.
3. If the change touches the alert rules (`demo/grafana/`), restart Grafana: `ssh cinipal-vm 'cd ~/cinipal && docker compose restart lgtm'`. Grafana reads the rules only at start.

## Good to know

- Only one connector may run at a time. Two connectors both answer Slack. `make deploy` and `make e2e-remote` stop the laptop connector.
- All ports are on 127.0.0.1 only. To open Grafana from the laptop: `ssh -L 3000:127.0.0.1:3000 cinipal-vm`, then open http://localhost:3000.
- Do not change Grafana's admin password. The `lgtm` health check logs in with the default `admin`/`admin`; with another password, `lgtm` stays unhealthy.
- Status: `ssh cinipal-vm 'cd ~/cinipal && docker compose ps'`
- Connector logs: `ssh cinipal-vm 'cd ~/cinipal && docker compose logs --tail=100 connector'`
- A reboot is safe. Docker starts at boot, and every service has `restart: unless-stopped`.
- Test evidence stays on the VM in `~/cinipal/e2e/runs/`. To copy one run: `scp -r cinipal-vm:cinipal/e2e/runs/<folder> e2e/runs/`
- The images are pinned: base images and `grafana/otel-lgtm` by digest, Claude Code by version (`agent/Dockerfile`). The pins are multi-arch, so amd64 and arm64 both work.

## Go back to the laptop

1. Stop the VM connector: `ssh cinipal-vm 'cd ~/cinipal && docker compose stop connector'`
2. Start the laptop: `make up`
3. Check: `curl -s localhost:8070/healthz` shows `"socket_mode":"connected"`.

## If something fails

- `cannot SSH`: check the alias with `ssh cinipal-vm true`.
- `bootstrap failed`: the SSH user needs passwordless sudo.
- A failed deploy leaves the laptop connector stopped. Run `make up` on the laptop to start it again.
- `not healthy after 5 min`: look at `docker compose ps` and the connector logs on the VM.

## Encryption at rest (required)

The VM disk that holds Docker's data root must be encrypted before Cinipal is installed. All Cinipal persistent state is under Docker named volumes and the Postgres volume below that data root (normally `/var/lib/docker`): `cinipal-pg`, `connector-data`, `cinipal-kb`, `standin-data`, and each `cinipal-agent-state-*` volume.

Choose one host-disk pattern:

- **Linux LUKS (preferred for a customer VM):** provision Ubuntu with full-disk encryption, or add a LUKS volume and move Docker's data root onto it. For a separate LUKS mount, stop Docker, move `/var/lib/docker` to the encrypted mount, set `"data-root"` in `/etc/docker/daemon.json`, then start Docker. The device chain must include a `crypt`/`crypto_LUKS` layer.
- **Cloud volume encryption:** use the cloud provider's encrypted VM volume (for example default EBS encryption with a KMS key). This encryption is transparent to the guest, so the live check cannot independently prove it from block devices. Verify the control-plane setting during provisioning and pass an attestation string as below.

After the stack is up, run the live check on the VM:

```bash
cd ~/cinipal
python3 scripts/encryption_check.py
# Cloud-transparent encryption, after verifying the cloud control-plane setting:
python3 scripts/encryption_check.py --cloud-encrypted aws-ebs-default
```

The check reads `docker info`, resolves the mount source of `DockerRootDir`, exits 0 when encrypted, 1 when unencrypted or unknown, and 2 when the Docker/Linux inspection tools are unavailable. It is intentionally not part of `make test` because it inspects the live host.

Application-level envelope encryption is separate from the host disk rule: integration credentials and free-form customer/tool text columns in Postgres are encrypted through `common/crypto.py` with AES-256-GCM and the org key table from M02-02. The KEK comes from `CINIPAL_KMS_KEY_ID` or the mode-0600 local key file named by `CINIPAL_KEK_FILE`; it is mounted read-only only into services that decrypt data and never into per-turn agent containers. Lookup keys, ids, timestamps, hashes, and other metadata needed for indexing remain plaintext; the host-disk rule above covers those bytes.

## Container hardening and exceptions

All first-party Cinipal services (`orders-sync`, `standin`, `web`) and per-turn `cinipal-agent` containers run non-root (`USER 1000:1000` or `USER agent`), with all Linux capabilities dropped (`cap_drop: [ALL]`), privilege escalation disabled (`security_opt: ["no-new-privileges:true"]`), and read-only root filesystems (`read_only: true`) with writable named volumes and `/tmp` tmpfs. Run `python3 scripts/hardening_check.py` against a running stack to verify live containers.

Documented exceptions:
- **`connector`**: mounts `/var/run/docker.sock` to spawn per-turn `cinipal-agent` containers (`docker run`). It still drops all Linux capabilities (`cap_drop: [ALL]`), enables `no-new-privileges:true`, and uses `read_only: true`, but retains root access for the host Docker socket until the runner split is adopted.
- **`postgres`**: upstream `postgres:16-alpine` starts its entrypoint as root to initialize `/var/lib/postgresql/data` and immediately drops privileges to UID 70 (`postgres`). It drops all capabilities except `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETGID`, `SETUID` and sets `no-new-privileges:true`.
- **`lgtm`**: upstream `grafana/otel-lgtm` is a bundled multi-process demo image (Grafana, Loki, Prometheus, OTel Collector) that manages its own internal users and writable paths.

## Edge TLS termination (Caddy, TLS 1.2+)

Production deployments terminate TLS at the edge with **Caddy** (`deploy/edge/compose.yml`, `deploy/edge/Caddyfile`), sitting in front of the web app (`web:3100`) and the gateway/connector public port (`connector:8070`).

- **Protocol & ciphers:** `protocols tls1.2 tls1.3` with modern AEAD cipher suites only; TLS 1.0 and TLS 1.1 are refused.
- **Certificates:**
  - **Customer CA / mounted secret (default `deploy/edge/Caddyfile`):** mount your certificate and key into `/run/secrets/tls` (`CINIPAL_TLS_CERTS_DIR=/etc/cinipal/tls`). Never commit private keys to the repository.
  - **Automatic ACME (`deploy/edge/Caddyfile.acme`):** set `CINIPAL_EDGE_HOST` and `CINIPAL_ACME_EMAIL` and mount `deploy/edge/Caddyfile.acme` as `/etc/caddy/Caddyfile:ro`.
- **Outbound HTTP:** `gateway/http.py` enforces `ssl.TLSVersion.TLSv1_2` minimum on outbound TLS connections and refuses plain `http://` to any destination outside localhost.
- **Dev-only profile:** the root `docker-compose.yml` binds plain HTTP on `127.0.0.1` loopback for local development only.
- **Live check:** run `python3 scripts/tls_check.py --host <edge-host> --port 443` to verify with `openssl s_client` that TLS 1.0 and TLS 1.1 fail and TLS 1.2 succeeds.
