# Nucipal MVP: build spec and happy-path test

Frozen on 28 Nov 2026, about 21:15. A change to an interface or to a check needs one line in `loop/CHANGES.md` with the reason.

Scope: one happy path. Nothing else.

## 1. The happy path

1. A person runs `make incident`. The fault starts in the demo system.
2. The alert fires in Grafana.
3. The incident tool opens an incident channel in Slack.
4. The Nucipal bot joins the channel. It starts a headless Claude Code session by itself.
5. The agent reads logs and metrics. It cannot write.
6. The bot posts the root cause with its evidence.
7. The bot posts a proposed fix with Approve and Deny buttons.
8. A person clicks Approve.
9. Plain code runs the one fix. The alert goes back to normal. The incident is marked resolved.

## 2. Hard rules

1. Use only the hackathon test Slack workspace, the hackathon VM, and this repo. Use no other account, connector, cloud project or data source.
2. Every program that talks to Slack calls `auth.test` first. It stops if the workspace URL does not hold `SLACK_TEAM_DOMAIN`.
3. Fictional data only: company Acme, engineer Ana, service `orders-sync`.
4. Secrets live only in `.env`. Never print a token. Never write a token to Slack, to a log, or to the evidence folder.
5. No `git push`.
6. Only one connector process is connected to Slack at a time. Slack sends each event to one connection only.
7. The agent cannot write. Plain code runs the fix, and only after a click on Approve.

## 3. Layout

```
docker-compose.yml   root file, includes each folder's compose.yml   (orchestrator)
Makefile             up, down, incident, reset, preflight, e2e       (orchestrator)
.env, .env.example   settings and secrets (.env is git-ignored)
demo/                orders-sync app, load generator, Grafana files, compose.yml
standin/             stand-in incident tool, compose.yml
connector/           Slack connector, compose.yml
agent/               agent image, prompt, schemas, replay fixture, compose.yml
kb/                  mock knowledge base (Markdown, hand-written)
e2e/                 happy-path test and preflight checks, compose.yml
slack/               the two Slack app manifests
loop/                STATE.md, LOG.md, NEEDS_HUMAN.md, CHANGES.md, REPORT.md
docs/build-spec.md   this file
```

Each folder has one owner during a build wave. An owner writes only inside its folder.

## 4. Services

Compose project name: `nucipal`. Network: `nucipal_default`. Each folder gives a `compose.yml`; the root file uses `include:`. Containers use Python 3.12 unless noted. Each service has a health check.

| Service | Port | What it does |
|---|---|---|
| `lgtm` | 3000 (Grafana), 4317 and 4318 (OTLP) | Image `grafana/otel-lgtm`. Loki, Prometheus, Grafana in one container. Anonymous access with the Viewer role. Alert rules come from files in `demo/grafana/`. |
| `orders-sync` | 8080 | The demo app. It also runs the load generator and writes the mock history at start. |
| `standin` | 8090 | The stand-in incident tool. It gets the Grafana webhook and opens the Slack channel. |
| `connector` | 8070 | The Nucipal Slack connector. Socket Mode. It starts the agent with `docker run` (Docker socket mounted). |
| `agent` | none | Image `nucipal-agent:latest`. Not a running service. The connector starts one container per agent turn. |
| `e2e` | none | The test runner. Started with `docker compose run --rm e2e`. Docker socket mounted. |

### 4.1 `orders-sync` (folder `demo/`)

| Endpoint | Effect |
|---|---|
| `GET /healthz` | 200 when ready. |
| `GET /prices/{sku}` | Business endpoint. The load generator calls it. |
| `POST /admin/fault/nightly-price-import` | Starts the fault: the "nightly price import" resets the price cache. Stale prices follow. |
| `POST /admin/fix/rebuild-price-cache` | The one fix. Needs headers `X-Approved-By` and `X-Proposal-Id`. Without them: 400. |
| `GET /admin/audit` | JSON list of fix calls: `[{ts, action, approved_by, proposal_id}]`. |
| `POST /admin/reset` | Test helper: fault off, cache fresh, audit list empty. |

Telemetry, sent with OpenTelemetry (OTLP) to `lgtm`:
- Metric `orders_sync_stale_price_ratio` (0 to 1). Normal: under 0.05. During the fault: over 0.5 within 20 seconds.
- Metric `orders_sync_price_cache_age_seconds`.
- Logs with `service_name="orders-sync"`: normal request lines; at the fault, lines from the import job and the cache reset, then repeated stale-price warnings.
- Logs with `service_name="payment-webhook"`: loud `TLS handshake` errors at ERROR level. They start in the mock history, long before the fault, and do not change at the fault. This is the false lead.
- Mock history: at start, the app writes about 2 hours of older log lines and metric points, so the system does not look empty.
- Export interval: 5 seconds.

Grafana (folder `demo/grafana/`):
- Alert rule `StalePrices`: `orders_sync_stale_price_ratio > 0.2`, check every 10 seconds, pending period 0. Labels: `service=orders-sync`, `severity=critical`.
- Contact point: webhook to `http://standin:8090/alert`, with "resolved" messages on.
- Notification policy: `group_wait` 0s, `group_interval` 10s.
- The demo owner states in `demo/README.md` the working URLs for log and metric queries: `LOKI_URL`, `PROM_URL`, `GRAFANA_URL`.

### 4.2 `standin` (folder `standin/`)

Uses the Slack bot token `STANDIN_SLACK_BOT_TOKEN` (app "Incident Tool (stand-in)").

| Endpoint | Effect |
|---|---|
| `POST /alert` | Grafana webhook. On `firing`: create the public channel `inc-<mmdd>-<hhmmss>-stale-prices` (unique per run), post the alert details (block_id `incident_alert`), set the topic `Status: investigating`. If `STANDIN_INVITE_HUMAN=1`, invite `SLACK_HUMAN_USER_ID`. On `resolved`: post `Alert resolved` (block_id `incident_resolved`), set the topic `Status: resolved`. |
| `GET /incidents` | JSON list: `[{alert, channel_id, channel_name, opened_at, resolved_at}]`. |
| `POST /archive-old` | Test helper: archive all `inc-` channels that this app made. |
| `GET /healthz` | 200 when ready. |

The alert message must not hold the answer. It holds only what Grafana sends: rule name, labels, value, time.

### 4.3 `connector` (folder `connector/`)

Bolt for Python, Socket Mode. Tokens: `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN` (app "Nucipal").

Behaviour:
1. On `channel_created` with a name that starts with `INCIDENT_CHANNEL_PREFIX` (default `inc-`): join the channel. Post "I am on it" (block_id `nucipal_ack`).
2. Wait up to 20 seconds for the first message of the incident tool. Its text is the alert context.
3. Start the agent, turn `investigate` (see 4.4). Show progress by updating one status message.
4. Post the root cause (block_id `nucipal_root_cause`): summary, evidence with quoted log lines, what was ruled out, confidence.
5. Post the fix proposal (block_id `nucipal_fix_proposal`): action, target, reason, and two buttons. Action ids: `approve_fix` and `deny_fix`. Button value: the proposal id.
6. On `approve_fix`: `ack()` within 3 seconds. Use `chat.update` (never `respond()`): remove the buttons, write `Approved by <@USER>`. Run the fix: `POST http://orders-sync:8080/admin/fix/rebuild-price-cache` with `X-Approved-By: <slack user id>` and `X-Proposal-Id`. Then start the agent, turn `verify`. Post the recovery message (block_id `nucipal_recovery`).
7. On `deny_fix`: remove the buttons, write `Denied by <@USER>`. No fix.
8. A proposal works once: `pending -> approved -> executed`. A click on a proposal that is not `pending` does nothing.
9. Fix allow-list: `rebuild_price_cache` on `orders-sync`. Any other proposal is posted as text without an Approve button.

Internal HTTP API on port 8070:

| Endpoint | Effect |
|---|---|
| `GET /healthz` | `{ok, socket_mode: "connected", bot_user_id, team_domain}` |
| `GET /events?channel=<id>` | The event log of one incident, ordered by time. |
| `POST /test/slack-action` | Only when `E2E_TEST_HOOKS=1`. Body: a `block_actions` payload. The connector passes it to `app.dispatch(BoltRequest(mode="socket_mode", body=payload))`. |

Event log: one JSON object per event, `{ts, incident_id, type, data}`. `incident_id` is the Slack channel id. Types, in happy-path order:
`channel_seen`, `bot_joined`, `agent_started`, `root_cause_posted`, `fix_proposed`, `fix_approved`, `fix_executed`, `agent_resumed`, `recovery_posted`, `agent_finished`. Also `fix_denied` and `error`.
- `agent_started.data`: `{session_id, container, host, auth: "subscription"}`.
- `fix_approved.data`: `{user_id, user_name, proposal_id, click_source: "slack" | "test-hook"}`.
- `fix_executed.data`: `{action, target, http_status, proposal_id}`.

### 4.3.1 Clarifications (added 28 Nov, after the first build wave)

These points were open in the first text. They do not change a check.

- `agent_started` is logged once per incident. The connector logs it when the `init` line of the `investigate` turn arrives. `auth` is `subscription` unless the `init` line shows an API key source (`ANTHROPIC_API_KEY` or `apiKeyHelper`); then it is `api_key`. The raw value goes into `api_key_source`.
- `agent_resumed` is logged once, at the start of the `verify` turn. `agent_finished` is logged once, after the `verify` turn ends.
- `root_cause_posted.data`: `{message_ts, result}`. `result` is the full `investigate` result.
- `fix_proposed.data`: `{message_ts, proposal_id, action, target}`.
- `recovery_posted.data`: `{message_ts, result}`. `result` is the full `verify` result.
- Service URLs when a key is empty: `LOKI_URL=http://lgtm:3100`, `PROM_URL=http://lgtm:9090`, `GRAFANA_URL=http://lgtm:3000`. The compose files set these defaults.
- The connector and the stand-in read `AGENT_MODE`, `E2E_TEST_HOOKS` and `STANDIN_INVITE_HUMAN` from the compose `environment:` block, as `${KEY:-default}`. So `make e2e` can set them for one run.
- The preflight runs with the connector stopped. Only one Socket Mode process may be connected.

### 4.4 `agent` (folders `agent/` and `kb/`)

Image `nucipal-agent:latest`: Claude Code CLI, a non-root user, the mock knowledge base copied to `/kb`, and two read-only helper commands: `nucipal-logs '<LogQL>' [--since 2h]` and `nucipal-metrics '<PromQL>' [--since 2h]`. The helpers send GET requests only.

The connector starts a turn like this:

```
docker run --rm -i --name nucipal-agent-<incident_id>-<turn> --network nucipal_default \
  -e CLAUDE_CODE_OAUTH_TOKEN -e AGENT_MODEL -e AGENT_MODE -e LOKI_URL -e PROM_URL -e GRAFANA_URL \
  -v nucipal-agent-state-<incident_id>:/state \
  nucipal-agent:latest <turn>
```

- `<turn>` is `investigate` or `verify`. The input is one JSON object on stdin.
- `investigate` input: `{incident_id, channel_name, alert_text, started_at}`.
- `verify` input: `{incident_id, session_id, fix: {action, executed_at, approved_by}}`. It resumes the same session.
- Output on stdout: the stream-json lines of `claude -p`, passed through. Then ONE last line from the entry script:
  `{"type": "nucipal_result", "ok": true, "turn": "...", "session_id": "...", "auth": "subscription", "result": {...}}`
  or `{"type": "nucipal_result", "ok": false, "error": "..."}`.
- Claude Code flags: `-p`, `--output-format stream-json --verbose`, `--permission-mode dontAsk`, tools `Bash,Read,Grep,Glob` with an allow-list for the two helpers, `--json-schema`, no `--bare`, `CLAUDE_CONFIG_DIR=/state/claude`. `ANTHROPIC_API_KEY` is unset.
- `AGENT_MODE=replay`: the entry script prints the lines of `agent/fixtures/replay-<turn>.jsonl` with short pauses and never calls `claude`. Same output contract.

`investigate` result (`agent/schema-investigate.json`):

```
{
  "root_cause": {"summary": "...", "component": "<enum>", "trigger_component": "<enum>"},
  "evidence": [{"kind": "log", "query": "<LogQL>", "excerpt": "<exact part of one log line>", "ts": "..."},
               {"kind": "metric", "query": "<PromQL>", "value": 0.0, "ts": "..."}],
  "ruled_out": [{"component": "<enum>", "why": "..."}],
  "seen_before": {"count": 0, "source": "<kb file>"},
  "fix": {"action": "rebuild_price_cache" | "restart_service" | "none", "target": "<service>", "reason": "..."},
  "confidence": "high" | "medium" | "low"
}
```

Component enum, from the service card in the knowledge base: `price-cache`, `price-import`, `payment-webhook`, `orders-api`, `database`.

`verify` result (`agent/schema-verify.json`): `{"recovered": true, "metric": {"query": "...", "before": 0.0, "after": 0.0}, "summary": "..."}`.

Mock knowledge base (`kb/`, hand-written, fictional): one service card for `orders-sync`, one runbook for stale prices, two past incident notes. Story: the nightly price import resets the price cache; seen 6 times since August; a cache rebuild fixed it each time; the lasting fix is PR #482. The knowledge base must not hold log lines of the current run.

## 5. Settings (`.env`)

| Key | Meaning |
|---|---|
| `SLACK_TEAM_DOMAIN` | The test workspace name in its URL (`<this>.slack.com`). The guard of hard rule 2. |
| `SLACK_BOT_TOKEN` | App "Nucipal", `xoxb-`. |
| `SLACK_APP_TOKEN` | App "Nucipal", `xapp-`, scope `connections:write`. |
| `STANDIN_SLACK_BOT_TOKEN` | App "Incident Tool (stand-in)", `xoxb-`. The test also reads Slack with it. |
| `SLACK_HUMAN_USER_ID` | Optional. If empty, the code takes the workspace owner from `users.list`. |
| `CLAUDE_CODE_OAUTH_TOKEN` | From `claude setup-token`. |
| `AGENT_MODEL` | Default `sonnet`. |
| `AGENT_MODE` | `real` or `replay`. |
| `INCIDENT_CHANNEL_PREFIX` | Default `inc-`. |
| `STANDIN_INVITE_HUMAN` | `1` invites the person to each incident channel. Default `0` for test runs at night. |
| `E2E_TEST_HOOKS` | `1` turns on `POST /test/slack-action`. Default `0`. |

## 6. The happy-path test (`e2e/`)

One program. Command: `make e2e AGENT=real|replay CLICK=inject|wait`. It prints one line per check. Exit code 0: all checks passed. Exit code 1: a check failed. Exit code 2: the environment was not ready.

The test is written from this spec only. Its author does not read the code of the other folders.

### Step 0: clean start (not a product check)

All services healthy. `POST /admin/reset`. Alert `StalePrices` is normal. The connector says `socket_mode: connected`. Both Slack tokens pass `auth.test` and the domain guard. Old test channels are archived.

### Step 1: fire

`POST /admin/fault/nightly-price-import`. After this call the test touches nothing until the click.

### The 12 checks

| # | Check | Limit |
|---|---|---|
| 1 | The alert `StalePrices` is firing in Grafana. | 90 s after the fault |
| 2 | A new public channel with the prefix `inc-` exists. The incident tool made it, not the Nucipal bot. It holds the alert message. | 30 s after check 1 |
| 3 | The Nucipal bot is a member of the channel. | 15 s after check 2 |
| 4 | A session started by itself: event `agent_started` with a session id, a container name and `auth: subscription`. | 30 s after check 3 |
| 5 | The bot posted the root cause message in Slack. | 240 s after check 2 |
| 6 | The root cause is right: component `price-cache`, trigger `price-import`. It does not blame `payment-webhook`. | with check 5 |
| 7 | The evidence is real: each log excerpt is found in Loki in the time window of this run. At least one log excerpt exists. | with check 5 |
| 8 | After the root cause, the bot posted a fix proposal with exactly two buttons, Approve and Deny. The action is `rebuild_price_cache` on `orders-sync`. | 60 s after check 5 |
| 9 | Nothing was written before the click: `GET /admin/audit` is empty and the alert still fires. | at check 8 |
| 10 | After the click: the buttons are gone, the message names the person who clicked, and the audit list holds exactly one fix call with that person's id and the proposal id. | 15 s after the click |
| 11 | The alert is back to normal in Grafana. | 120 s after the fix |
| 12 | The incident is resolved: the stand-in posted `Alert resolved` and set the topic. The bot posted the recovery message with the metric before and after. No `error` event. No token text in any Slack message. | 180 s after the fix |

Checks 6 and 7 need the real agent. With `AGENT=replay` the test marks them "skipped".

The click:
- `CLICK=inject`: the test reads the real fix-proposal message from Slack, builds a `block_actions` payload from it with the person's user id, and sends it to `POST /test/slack-action`.
- `CLICK=wait`: the test prints the channel link and waits up to 15 minutes for a person to click in Slack.

Reading Slack: the test uses `STANDIN_SLACK_BOT_TOKEN`. It reads the connector's event log for timing, and it reads the Slack history at most once every 3 seconds.

Evidence: each run writes `e2e/runs/<UTC time>-<agent>-<click>/` with `result.json` (each check: pass, fail or skipped, measured time, limit), `slack-messages.json`, `events.json`, `agent-result.json`, `alert-states.json`, `summary.md`. No tokens in these files.

### Rungs

| Rung | Command | Agent | Click | Needs |
|---|---|---|---|---|
| 1 Demo system | `make e2e-demo` | none | none | Docker. Checks 1 and 11 with a direct fix call. |
| 2 Agent alone | `make e2e-agent` | real | none | The Claude token. Checks 6 and 7 on the JSON result. |
| 3 Plumbing | `make e2e AGENT=replay CLICK=inject` | recorded | injected | The Slack tokens. |
| 4 Full | `make e2e AGENT=real CLICK=inject` | real | injected | All tokens. |
| 5 Real click | `make e2e AGENT=real CLICK=wait` | real | a person | A person. |

Done: rung 4 is green 3 times in a row on the remote machine, and rung 5 passed once.

### Preflight (`make preflight`)

1. `.env` holds each key and each token has the right prefix.
2. Both Slack tokens pass `auth.test`. The workspace URL holds `SLACK_TEAM_DOMAIN`. Each token has the scopes of its manifest (header `x-oauth-scopes`).
3. Slack round trip: the stand-in app makes the channel `inc-preflight-<time>`. The Nucipal app gets `channel_created` over Socket Mode within 15 seconds, joins, and posts a message with one button. The stand-in token reads that message. 20 history reads in 60 seconds give no `ratelimited`.
4. With `CLICK=1`: a person clicks the button. The click arrives over Socket Mode. The payload is saved without tokens to `e2e/fixtures/real-block-actions.json`.
5. Docker works. The images are pulled or built.
6. The Claude token works: the agent image answers one short prompt, and the run shows no API key.
7. If the SSH alias `nucipal-vm` exists: `ssh -o BatchMode=yes nucipal-vm true` works, and the VM has Docker, 4 CPUs and 6 GB of free memory.
8. The preflight channel is archived.

## 7. Not in scope

The Deny path beyond the button itself. A second click. A wrong diagnosis. Two incidents at once. incident.io. The public page. A real knowledge base.
