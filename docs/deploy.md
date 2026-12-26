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

## Container hardening and exceptions

All first-party Cinipal services (`orders-sync`, `standin`, `web`) and per-turn `cinipal-agent` containers run non-root (`USER 1000:1000` or `USER agent`), with all Linux capabilities dropped (`cap_drop: [ALL]`), privilege escalation disabled (`security_opt: ["no-new-privileges:true"]`), and read-only root filesystems (`read_only: true`) with writable named volumes and `/tmp` tmpfs. Run `python3 scripts/hardening_check.py` against a running stack to verify live containers.

Documented exceptions:
- **`connector` and `agent-runner`** share a private Unix socket. Only `agent-runner` mounts `/var/run/docker.sock`. The runner has no network interface and accepts the fixed agent launch, stop and volume operations. Use a dedicated Docker host or rootless engine for production. Keep the runner socket volume private to these two services.
- **`postgres`**: upstream `postgres:16-alpine` starts its entrypoint as root to initialize `/var/lib/postgresql/data` and immediately drops privileges to UID 70 (`postgres`). It drops all capabilities except `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETGID`, `SETUID` and sets `no-new-privileges:true`.
- **`lgtm`**: upstream `grafana/otel-lgtm` is a bundled multi-process demo image (Grafana, Loki, Prometheus, OTel Collector) that manages its own internal users and writable paths.

## Edge TLS termination (Caddy, TLS 1.2+)

Production deployments terminate TLS at the edge with **Caddy** (`deploy/edge/compose.yml`, `deploy/edge/Caddyfile`). Caddy routes browser and public API requests to `web:3100`. The only public connector route is `POST /gateway/hooks/channel-join`, which requires its own webhook token.

Set `CINIPAL_CONNECTOR_SERVICE_KEY` to the same locally generated secret for web and connector. It authenticates internal investigation calls and connector usage, feedback, scratchpad, task, and assessment reads.

The edge Compose overlay requires `POSTGRES_PASSWORD`, `TOOLS_TOKEN_SECRET`, `CINIPAL_CONNECTOR_SERVICE_KEY`, `CINIPAL_RUNTIME_DATABASE_URL`, `CINIPAL_DBOS_DATABASE_URL`, and `CINIPAL_AUDIT_MAINTENANCE_DATABASE_URL`. Generate a different secret for each identity. For an existing Postgres volume, change the database role’s password before changing the Compose settings.

Run migrations with the schema owner’s DSN as `CINIPAL_MIGRATION_DATABASE_URL` in the one-shot process. From the repository root, run `docker compose run --rm -e CINIPAL_MIGRATION_DATABASE_URL --entrypoint python web -m app.store.migrate`. Create separate non-owner logins for the application and audit maintenance, then apply [the grants](../db/provision-runtime.sql) as the schema owner with `psql -v runtime_role=cinipal_runtime -v maintenance_role=cinipal_audit_maintenance -f db/provision-runtime.sql`. Reapply the grants when upgrading an existing deployment. Configure the web, tools, and connector with the application DSN. Give only the connector the maintenance DSN, which can expire audit partitions older than 30 days. Give the separate DBOS role ownership of its system schema or database. For an existing deployment, retain the DBOS checkpoint database and arrange ownership of the existing `dbos` schema and objects before replacing its login.

The Streamable HTTP MCP endpoint is `/mcp/v2`. Register its full HTTPS URL as a resource with the configured OIDC issuer and register MCP clients with that issuer. The issuer must support PKCE and issue RFC 9068 JWT access tokens for the resource with the scope `CINIPAL_MCP_OAUTH_SCOPE`, which defaults to `cinipal:mcp`. A user signs in to Cinipal once to establish their organization identity. MCP keys remain available for clients that use manual bearer authentication. Organization-wide investigation discovery requires an OAuth administrator.

Agent turns run on the `cinipal_agents` network with CPU, memory and process limits. The connector and tools services join that network to provide the knowledge and tool endpoints. Set `CINIPAL_DOCKER_SOCKET` to the socket of the dedicated engine running the stack. The runner reuses the named knowledge and agent state volumes on that engine.

Before upgrading to DBOS application version 3, let active workflows finish on their original connector version. Resolve or cancel paused investigations before stopping that connector. DBOS recovers checkpoints with their matching application version.

Alert intake redacts payloads, labels and annotations on write. The retention job redacts older rows in batches and removes raw payloads and annotations after 30 days. Sanitized labels, deduplication keys and investigation links remain available. Retention for raw investigation data and agent volumes is tracked separately.

- **Protocol & ciphers:** `protocols tls1.2 tls1.3` with modern AEAD cipher suites only; TLS 1.0 and TLS 1.1 are refused.
- **Certificates:**
  - **Customer CA / mounted secret (default `deploy/edge/Caddyfile`):** mount your certificate and key into `/run/secrets/tls` (`CINIPAL_TLS_CERTS_DIR=/etc/cinipal/tls`). Never commit private keys to the repository.
  - **Automatic ACME (`deploy/edge/Caddyfile.acme`):** set `CINIPAL_EDGE_HOST` and `CINIPAL_ACME_EMAIL` and mount `deploy/edge/Caddyfile.acme` as `/etc/caddy/Caddyfile:ro`.
- **Outbound HTTP:** `gateway/http.py` enforces TLS 1.2 or later for its HTTPS client. Read tools require HTTPS for external destinations. Local development may use HTTP for loopback and explicitly named internal services in `TOOLS_INTERNAL_HTTP_HOSTS`.
- **Dev-only profile:** the root `docker-compose.yml` binds plain HTTP on `127.0.0.1` loopback for local development only.
- **Live check:** run `python3 scripts/tls_check.py --host <edge-host> --port 443` to verify with `openssl s_client` that TLS 1.0 and TLS 1.1 fail and TLS 1.2 succeeds.

## Encryption at rest (AES-256)

Every stored byte is encrypted at rest with AES-256 across two layers:

### 1. Host disk encryption (Docker data root & Postgres volume)

All Docker named volumes (`cinipal-pg`, `connector-data`, `cinipal-kb`, `standin-data`, and per-incident `cinipal-agent-state-*`) live under the Docker data root (`/var/lib/docker`). Production hosts must place the Docker data root on an AES-256 encrypted volume using either **LUKS2** on Linux VMs or **cloud KMS volume encryption**.

**Option A — LUKS2 on a dedicated Linux VM disk (e.g. `/dev/sdb`):**

```bash
# 1. Stop Docker and format the dedicated disk with LUKS2 (AES-256-XTS: 512-bit XTS key).
sudo systemctl stop docker docker.socket
sudo cryptsetup luksFormat --type luks2 --cipher aes-xts-plain64 --key-size 512 /dev/sdb
sudo cryptsetup open /dev/sdb cinipal-docker

# 2. Create ext4 and move the Docker data root onto the encrypted volume.
sudo mkfs.ext4 -L cinipal-docker /dev/mapper/cinipal-docker
sudo mkdir -p /var/lib/docker
sudo mount /dev/mapper/cinipal-docker /var/lib/docker

# 3. Persist across reboots (/etc/crypttab + /etc/fstab), then start Docker.
UUID="$(sudo blkid -s UUID -o value /dev/sdb)"
echo "cinipal-docker UUID=${UUID} none luks,discard" | sudo tee -a /etc/crypttab
echo "/dev/mapper/cinipal-docker /var/lib/docker ext4 defaults,noatime 0 2" | sudo tee -a /etc/fstab
sudo systemctl start docker
```

**Option B — Cloud KMS volume encryption:**
- **AWS:** attach an EBS volume encrypted with a KMS CMK (AES-256) and mount it at `/var/lib/docker`.
- **GCP:** attach a Persistent Disk encrypted with Cloud KMS (CMEK) and mount it at `/var/lib/docker`.
- **Azure:** enable Disk Encryption at Host / CMK on the data disk mounted at `/var/lib/docker`.

**Live check:** run `python3 scripts/encryption_check.py` on the host. It reads `docker info` (`DockerRootDir`) and the mount source (`findmnt` + `lsblk` / `dmsetup` / `cryptsetup`) to confirm that the Docker data root sits on a `dm-crypt`/LUKS device. On cloud KMS-encrypted volumes where encryption is transparent to the guest OS, pass `--cloud-kms-verified` (or set `CINIPAL_HOST_DISK_KMS=1`).

### 2. Application-level envelope encryption (D19 / D25)

Postgres stores sensitive columns encrypted with AES-256-GCM through the shared `common/crypto.py` module and the `org_keys` table:
- **Key hierarchy:** one versioned 256-bit DEK per org in `org_keys.wrapped_dek`, wrapped with RFC 3394 AES-256 key wrap by the KEK.
- **KEK source:** Set `CINIPAL_KMS_KEY_ID` to an AWS KMS key and `AWS_DEFAULT_REGION` to its region. Give each service workload credentials with `kms:Encrypt` and `kms:Decrypt` on that key. For file provisioning, generate 32 random bytes in base64 outside the repository and set `CINIPAL_KEK_FILE`. On Linux use owner-only write access and group 1000 read access (`chgrp 1000` and `chmod 0640`). The control plane, connector and tool server mount the file read-only. Provision the key before starting production services.
- **Per-record protection:** fresh 96-bit random nonce per encryption and canonical `(org_id, purpose, record_id)` Additional Authenticated Data (AAD).
- **O(1) key rotation:** rotating the KEK re-wraps `org_keys.wrapped_dek` in place without re-encrypting stored ciphertext rows; rotating an org DEK activates a new version while keeping previous DEKs readable.
- **Covered columns:** `secrets.ciphertext` (integration credentials) plus customer/tool text columns (`evidence.query_text_ciphertext`, `evidence.result_ciphertext`, `ledger_entries.payload_ciphertext`, `events.data_ciphertext`).
- **Legacy volume files:** `standin-data` (`incidents.json`, `counter.json`) remains covered by host-disk encryption. `events.jsonl` (M01-06), `runbook-drafts.json` and `judge-state.json` (M01-04) are imported into Postgres once, with redaction.

### 3. Raw telemetry retention (M14-01, REQ-ENG-153)

Observability queries to Loki and Prometheus run live and are never cached to `/data`. Raw tool outputs written by Claude Code into per-incident `cinipal-agent-state-<channel_id>` volumes under `/state/claude/` are swept automatically after an investigation closes (resolved, archived, judge-ended, or hang timeout):
- **`RAW_RETENTION_HOURS`** (default `24`; `0` deletes immediately on close): controls how long raw `/state/claude/` files remain after close.
- **Schedule:** the connector runs a sweep on startup and hourly thereafter; run `make retention-sweep` to trigger a manual sweep.
- **Preserved artifacts:** findings (`cinipal_result` in `events.jsonl`), the evidence ledger, and the session ID marker remain intact. Follow-up `ask` turns on a swept incident reply with a clear retention notice instead of starting an agent container.

### Pre-release verification

Use `make web-oidc-test` to exercise the built browser app with synthetic identities. The production contracts in CI also start a queued replay, read its evidence and run retention against PostgreSQL. The replay uses synthetic model output and makes no model-provider calls.

`make eval-gate` runs deterministic intake replays for every scenario in `evals/replay-manifest.json`. A scenario can declare a reason why it lacks a recorded model replay. For a fresh model comparison, record `python3 evals/gate.py --input-digest` before the model run. Include that value as `input_digest` and the mapping of scenario IDs to scored case IDs as `case_manifest` in the report passed to `python3 evals/gate.py --results <file>`. Historical model scores can be inspected with `--historical`.

The raw evidence scrub applies at the investigation's 24-hour close deadline. If a follow-up has used the same agent volume since the investigation closed, volume removal waits until 24 hours after the latest session activity. A shared volume is kept while any investigation using it is still active.
