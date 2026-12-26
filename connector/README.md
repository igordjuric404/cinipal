# connector: Cinipal Slack connector

Status: runs. Setup and commands: `README.md` and `CLAUDE.md` at the repo root.

Bolt for Python in Socket Mode, plus an HTTP API on port 8070 in the same process (spec 4.3). Tokens: `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN` (app "Cinipal"). At start it calls `auth.test` and stops if the workspace URL is not `<SLACK_TEAM_DOMAIN>.slack.com`.

Only one connector may be connected to Slack at a time (hard rule 6). Stop any copy on a laptop before you start one on the VM.

## What it does

1. `channel_created` with a name that starts with `INCIDENT_CHANNEL_PREFIX`: while the org setup checklist is open, post the checklist instead. Otherwise join and post "I am on it" (`cinipal_ack`).
2. Read the channel history every 2 s, up to 20 s, for the incident tool's first message. Its text is the alert context.
3. Run the agent turn `investigate` with `docker run` (spec 4.4). One status message (`cinipal_status`) shows the tool the agent runs now.
4. Post the root cause (`cinipal_root_cause`).
5. Post the fix proposal. Text block `cinipal_fix_proposal_text`, buttons in the actions block `cinipal_fix_proposal` (`approve_fix`, `deny_fix`, value = proposal id). A fix that is not `rebuild_price_cache` on `orders-sync` is posted as text only, block `cinipal_fix_proposal`.
6. Approve: `ack()`, then in a thread: check that the clicker is a person (`users.info`, not a bot), `chat.update` the buttons away ("Approved by @user"), `POST orders-sync:8080/admin/fix/rebuild-price-cache` with `X-Approved-By` and `X-Proposal-Id`, run the turn `verify`, post the recovery (`cinipal_recovery`).
7. Deny: buttons removed, "Denied by @user". No fix.
8. A proposal works once: `pending -> approved -> executed`. Other clicks do nothing.

Each agent turn has a time limit (`AGENT_TURN_TIMEOUT`, default 300 s). On a failure the bot posts a `cinipal_error` message and logs an `error` event. Error text is cleaned of anything that looks like a token.

Channels named `inc-preflight-...` get a one-button message instead (preflight step 3). A click logs `preflight_clicked` with the payload, without `token`, `response_url` and `trigger_id`.

## HTTP API (port 8070)

| Endpoint | Effect |
|---|---|
| `GET /healthz` | `{ok, socket_mode, bot_user_id, team_domain}`. 503 while Socket Mode is not connected. `GET /healthz?detail=connections` adds per-integration connected/needs-attention counts and redacted connection details. |
| `GET /events?channel=<id>` | Legacy event log of one incident. Without `channel`: all events. Open in test mode (`E2E_TEST_HOOKS=1` or `CINIPAL_LEGACY_EVENTS_OPEN=1`); otherwise it needs an admin personal API key. |
| `POST /test/slack-action` | Only with `E2E_TEST_HOOKS=1`. Body: a `block_actions` payload. The event `fix_approved` then has `click_source: "test-hook"`. |
| `POST /skills` | Create a skill. Body: the bytes of a `SKILL.md`. Any upload file name is ignored. |
| `PUT /skills/<name>/SKILL.md` | The same; 400 when the front matter `name` is not `<name>`. |
| `PUT /skills/<name>/<path>` | Store one supporting file. 409 before the skill exists. |
| `GET /skills`, `GET /skills/<name>` | Name and description of every published skill; one skill with its body. |
| `GET /internal/knowledge/skills/<name>` | Agent activation read: only the `SKILL.md` body, capped at 20,000 characters with a truncation marker. Needs the knowledge-search token. |

The `/skills` routes are internal until the public API has them. They need `Authorization: Bearer $SKILLS_API_KEY`, because
agent containers can reach this port; without the setting they return 404. Rules: `docs/knowledge-base.md`. Investigation and chat inputs carry a discovery block with at most 200 published skills (most recently used first), names and descriptions only; each activation writes `skill_invoked`.

Event log: Postgres table `events`, read at `GET /events` as `{id, ts, incident_id, type, data}`. Each event also writes one
append-only row to `audit_events` (`app/audit.py`): the same id, identity fields and references only, no results or parameters. The parameters,
result and reason of a run fix go to `action_history` (`app/store/action_history.py`), joined on `proposal_id`. No API or
Slack message reads it: only admins may see it. An old `/data/events.jsonl` is imported into `audit_events` once, at the
first start.

## Code

| File | What |
|---|---|
| `app/main.py` | Start, domain guard, Bolt handlers, HTTP API. |
| `app/flow.py` | The incident flow and the click handling. |
| `app/access.py` | Session owner follow-up gate (`can_follow_up`, `require_follow_up`) and admin trigger gate (`require_role`, `require_trigger_admin`). |
| `app/agent.py` | `docker run` for one turn, stdout reader, time limit. |
| `app/messages.py` | Pure text and block builders. No Slack calls. Easy to test. |
| `app/outbound.py` | HTTP client for integration calls (`orders-sync`). Each call writes one `integration_call` row to `audit_events`. |
| `app/eventlog.py` | JSON-lines event log with an index in memory. |
| `app/kb.py` | Knowledge base: seeding the volume, front matter, "seen before" count, runbook and note writes. |
| `app/skills.py`, `app/skills_api.py` | Skill store: the `SKILL.md` rules, saving and reading; the internal `/skills` routes. |
| `app/skill_activation.py` | Detects `cinipal-knowledge skill <name>` calls in agent stream lines. |
| `app/runbook.py` | Feature B: the runbook draft turn, its buttons, the edit modal, saved drafts. |
| `app/issues.py`, `app/issue_match.py` | After the root cause: link the investigation to a known issue (same component, similar cause text), or propose a new issue. Only a click creates an issue or removes a link. |
| `app/judge.py` | Demo only: the pinned judge button in `#incidents` and its guards. |
| `app/paging/` | Paging adapters (PagerDuty first), on-call roster, setup test, routing hold, and the daily digest. Live writes stay off until M08-10. |

Settings besides `.env`: `LOKI_URL`, `PROM_URL`, `GRAFANA_URL` are passed to the agent. If `.env` does not set them, the connector uses `http://lgtm:3100`, `http://lgtm:9090`, `http://lgtm:3000` (the lgtm container in this stack). Also `ORDERS_SYNC_URL` (default `http://orders-sync:8080`), `AGENT_IMAGE`, `AGENT_NETWORK`, `AGENT_TURN_TIMEOUT`, `ISSUE_MATCH_THRESHOLD` (default 0.55), and `CINIPAL_ADMIN_SLACK_IDS` (comma-separated Slack user IDs treated as admins by `app/access.py` as an interim fallback until M04 roles are wired everywhere).

## Run

From the repo root (the root compose file includes this one; the agent image `cinipal-agent:latest` must exist):

    docker compose up -d --build connector
    curl -s localhost:8070/healthz
