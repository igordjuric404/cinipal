# Test contract for features C, D2 and D1

The locked tests check these points. Build to them. Tests: `e2e/scenarios_check.py` (C),
`e2e/judge_check.py` (D2), `e2e/deploy_check.sh` (D1). The answer table is
`e2e/lib/scenarios.py`. Product code must never read or copy it.

## C: many random incidents

### Demo app endpoints (orders-sync)

| Call | Body | Answer |
|---|---|---|
| `POST /admin/fault/{kind}` | `{"<param>": "<value>"}` | 2xx, `{"kind": "<kind>", ...}` |
| `POST /admin/fault/random?dry=1` | `{}` | `{"kind": "<kind>"}`. Starts nothing. |
| `POST /admin/fault/random` | `{}` | Exactly `{"started": true}`. No kind, no params. |
| `GET /admin/state` | | `{"faults": [{"kind": "...", "params": {...}}]}`. Empty list when calm. |
| `POST /admin/reset` | | Clears every fault and the audit list. Alerts are normal again within 120 s. |
| `POST /admin/fix/{path}` | `{"<param>": "<value>"}` or `{}` | Headers `X-Approved-By`, `X-Proposal-Id`. |
| `GET /admin/audit` | | A list of entries `{action, params, approved_by, proposal_id}`. |

- Every fix call is logged in the audit list. That includes a call with the right action but a wrong parameter.
- `approved_by` is the `X-Approved-By` header, and `proposal_id` is the `X-Proposal-Id` header.
- Only the right action with the right parameter clears the fault.

| Kind | Param | Alert | Component | Fix path (action) | Fix body |
|---|---|---|---|---|---|
| stale-price-import | batch | StalePrices | price-cache (trigger price-import) | rebuild-price-cache | `{}` |
| supplier-rate-limit | supplier | StalePrices | supplier-sync | lower-sync-rate | `{"supplier"}` |
| supplier-outage | supplier | StalePrices | supplier-sync | none: needs a person | |
| db-pool-exhausted | pool | OrdersSyncErrors | database | restart-worker-pool | `{"pool"}` |
| bad-feature-flag | flag | OrdersSyncErrors | feature-flags | disable-flag | `{"flag"}` |
| queue-consumer-stuck | consumer | OrderQueueBacklog | order-queue | restart-consumer | `{"consumer"}` |
| webhook-key-rotated | key_id | PaymentWebhookFailures | payment-webhook | reload-signing-key | `{"key_id"}` |

The action name is the path with `_` in place of `-`, for example `restart_worker_pool`.

### Alerts, dashboard, logs

- There are 4 Grafana alert rules, titled `StalePrices`, `OrdersSyncErrors`, `OrderQueueBacklog` and `PaymentWebhookFailures`. Each rule queries Prometheus metrics.
- When a fault starts, only its own alert fires, within 90 s.
- A wrong fix leaves the alert firing for at least 60 s. The right fix makes it normal within 120 s.
- One dashboard has "Acme" in its title. Its panel queries use every metric name of the 4 rules.
- Logs go to Loki with `service_name`, `severity_text` and a `component` label or structured metadata.
- The fault's log lines hold the test's parameter value.
- Each fault has a false lead. This is a WARN or ERROR message from another component (or another service). It must be new: not background noise, not the TLS handshake warning. It starts when the fault starts, or up to 5 min before.
- Background noise: in 5 quiet minutes there are 3 or more different WARN messages, and no alert fires.
- No banned word appears anywhere. That covers log lines, stream labels, structured metadata, Prometheus metric names and label values, and alert rule labels and annotations.
  - The banned words are: the 7 kind ids, the 6 action names (both forms), "root cause", "scenario", "false lead" and "nonce".
  - Any case and any separator count, for example `rootCause` and `db_pool exhausted`.

### Slack messages (connector) and agent

- Root cause: a bot message with block `cinipal_root_cause`.
  - It has a line that starts with `*Component*: \`<component>\``.
  - For stale-price-import, it also has a line that starts with `*Trigger*: \`price-import\``.
- Evidence: block `cinipal_root_cause_evidence`.
  - Log excerpts are in backticks.
  - At least one excerpt holds the parameter value and is in Loki word for word.
- Fix proposal: a block id that starts with `cinipal_fix_proposal`.
  - It has a line that starts with `*Action*: \`<action>\``.
  - It shows the parameter value and has a button `approve_fix`. The button value is the proposal id.
- The no-fix kind (supplier-outage) posts a `cinipal_fix_proposal*` block that says "person".
  - It names no action. The `*Action*:` line is checked, or the `*Why*:` line when there is no Action line.
  - It has no buttons.
  - Nothing is written for 60 s.
- Approve: there is exactly one audit entry. `approved_by` is the Slack user id of the person who clicked, and `proposal_id` is the button value. The incident is then resolved by the stand-in (block `incident_resolved`).
- Agent containers:
  - The name is `cinipal-agent-<channel id>-investigate`, and the image is `cinipal-agent:latest`.
  - `AGENT_MODE=real`.
  - The env keys are only the image's own keys plus `CLAUDE_CODE_OAUTH_TOKEN`, `AGENT_MODEL`, `AGENT_MODE`, `LOKI_URL`, `PROM_URL` and `GRAFANA_URL`.
  - `/kb` is mounted read-only.
  - There is no docker.sock, no privileged mode, and no `docker exec` or `docker cp` into the container.
- The connector event `agent_started` carries `session_id`, the Claude Code session id of the investigate turn. Claude Code writes that session file itself.
- The agent's input holds no kind id and no parameter value.
- A `cinipal-logs` result holds the value.
- No tool call touches `/admin/`.
- The results of `cinipal-logs` and `cinipal-metrics` hold no banned word.

## D2: the judge button

- The connector reads `JUDGE_COOLDOWN_S`, `JUDGE_HANG_S` and `JUDGE_DAILY_CAP` from its env, and its compose file passes them through.
- `#incidents` holds exactly one pinned bot message.
  - It has the block `fake_incident_start` and exactly one button, `start_fake_incident`.
  - Its text says "fake incident".
- A press calls `POST /admin/fault/random` with no dry flag. The answer tells the connector nothing.
- While an incident runs, the start message shows "Running" and the channel link `<#C...>`, and it has no button.
- Idle means the start message has the `start_fake_incident` button again.
- Each press gets a thread reply under the start message.
  - A start reply names the presser as `<@U...>`.
  - A refusal says "One incident at a time", or "cooldown" (or a seconds count), or "daily".
- Two presses at the same moment give one incident, exactly one start reply, exactly one "One incident at a time" reply, and no other reply.
- The cooldown starts when the incident ends. The end is when the incident is resolved or hits the hang reset.
- The daily cap counts started incidents.
- Hang reset: after `JUDGE_HANG_S` with no fix, the connector does three things. It posts "Reset after" in the incident channel, clears the fault, and puts the button back.
- The guards (cooldown and count) are saved in `/data/judge-state.json`. A connector restart keeps them.
- Text that judges see never holds the kind or a parameter value.

## D1: deploy

- Declare `.PHONY: deploy bundle`. A folder `deploy/` exists, so without `.PHONY` the command `make deploy` does nothing and exits 0.
- `make deploy HOST=<ssh host alias> SSH_CONFIG=<ssh config file>` must use SSH and scp only. It must not use `docker exec`, `docker cp`, `docker save` or a push from the laptop. It does these steps:
  - Install Docker and make. The test VM has no systemd, so fall back to `service docker start`.
  - Add the user `cinipal` to the `docker` group.
  - Copy `git archive HEAD` to `/home/cinipal/cinipal`.
  - Write `DEPLOYED_COMMIT` (the commit hash) and `.env`. The `.env` file has mode 600 and the owner `cinipal`.
  - Build the images on the VM, so the VM has its own build cache.
  - Run `up --wait`.
  - Stop the laptop connector. The step must not fail when the connector is already stopped.
  - Print a last line that contains "ready".
- Time limits: a fresh VM ≤ 1200 s, an update ≤ 300 s.
- The VM tree must equal `git archive HEAD`. Only `.env`, `DEPLOYED_COMMIT` and `e2e/runs/` may be added.
- After a reboot, all 4 services come back healthy by themselves within 300 s. This needs `restart: unless-stopped`, and Docker must start at boot.
- Pins:
  - `grafana/otel-lgtm` and every `FROM` in `connector/`, `standin/`, `demo/` and `agent/` are pinned by `@sha256:`.
  - `agent/Dockerfile` has `ARG CLAUDE_CODE_VERSION=x.y.z`, and `claude --version` shows that version.
- Images on the VM: `cinipal-agent`, `cinipal-connector`, `cinipal-standin`, `cinipal-e2e` and `cinipal-orders-sync`. No token value may be in any layer or in an image's env.
- Ports are published on 127.0.0.1 only. Only sshd listens outside loopback.
- After a plain start, `POST /test/slack-action` gives 404.
- `make e2e-strict AGENT=real CLICK=inject` works on the VM as the user `cinipal`.
- `make bundle` writes `dist/cinipal-bundle.tar.gz`.
  - It holds `git archive HEAD`, `DEPLOYED_COMMIT` and `deploy/setup-vm.sh`.
  - It holds no `.env` and no token.
- `./deploy/setup-vm.sh` runs on the VM in the unpacked folder, with `.env` next to it. It gives the same result as `make deploy`, and its last line contains "ready".
