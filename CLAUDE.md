# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Setup from zero is in `README.md`. The hackathon build history (night plan, build-loop log, report, test disputes) is in `docs/history/`; it is not current. Changes to the development setup are logged in `docs/DEV-CHANGES.md`. The product research (Resolve AI and Traversal, deep spec, gap maps) is in `docs/product/`; the implementation plan, tickets and tracker are in `docs/plan/` (update a ticket's `status:`, then `make plan`).

## Commands

Everything runs in Docker through the `Makefile` and `e2e/mk/*.mk`. Nothing is installed on the host. `make help` lists every target.

Fast checks first: `make test` (unit tests in `tests/`, `control/tests/` and `control/web/`) and `make lint` (ruff, tsc, shellcheck). They need no `.env`, no Slack and no model, and CI runs them on every push that changes more than the files in `paths-ignore` (`.github/workflows/ci.yml`). There is no formatter or type checker.

| Command | What it does | Talks to |
|---|---|---|
| `make test` / `make lint` | Python and web app tests / ruff, tsc and shellcheck, in Docker (`tests/compose.yml`). | — |
| `make web-mock` | The web app on mock data with live reload, `http://localhost:3102`. | — |
| `make web-oidc-test` | The built web app with Postgres and a test sign-in provider, `http://localhost:3100`. | — |
| `make plan` | Rebuild the board in `docs/plan/TRACKER.md` from the ticket files and check the plan. | — |
| `make up` | Build the agent image and changed services, start 6 services, wait for health. Keeps the pinned judge button in `#incidents`. | Slack |
| `make down` / `ps` / `logs` | Plain compose. `down` loses Loki and Prometheus data (lgtm has no volume). | — |
| `make build` | Build the agent image and the test-profile images. | — |
| `make incident [SCENARIO=<kind>]` | Start a random fault, or one kind. The full loop then runs. | Slack, model |
| `make reset` | Clear every fault and the fix audit list on `orders-sync`. | — |
| `make demo-ready` | After tests: wipe the judge state, `make up`, `make reset`, run `scripts/end_state.py`. | Slack |
| `make preflight[-click]` | Stop the connector, check tokens and scopes, restart it. | Slack, small model call |
| `make e2e-demo` | Fault → alert → direct fix → alert clears. No agent. | — (see Gotchas) |
| `make e2e-agent` | One real investigate turn. | Model |
| `make e2e AGENT=real\|replay CLICK=inject\|wait` | `e2e/happy_path.py`. | Slack, model if real |
| `make e2e-strict` | Happy path plus container, session and leak checks. | Slack, model |
| `make e2e-ask`, `e2e-runbook`, `e2e-runbook-discard` | Feature A and B tests. Space `e2e-ask` runs 7+ min apart. | Slack, model (discard: replay) |
| `make e2e-scenarios [PHASE=all\|demo\|agent] [KINDS=a,b]` | Feature C, all 7 kinds. `e2e-scenarios-demo` makes no Slack posts or model calls, but it starts the whole stack, and the connector exits without valid Slack tokens. | Slack, model |
| `make e2e-scenarios-hermetic [KINDS=a,b]` | The demo phase with only `lgtm` and `orders-sync` running (~17 min). | — |
| `make gate` | `lint`, `test` and every e2e test in order, then `demo-ready`. Stops at the first failure. | Slack, model |
| `make e2e-judges`, `e2e-judges-real` | Judge-button guards. Clears the saved guards first (`make judge-reset`). | Slack (real: model) |
| `make deploy HOST=<ssh host>` | Stop the laptop connector, copy `git archive HEAD` and `.env` to the VM, set it up. See `docs/deploy.md`. | VM |
| `make e2e-remote HOST=...` | Stop the laptop stack, run `e2e-strict` on the VM, then `make up` there. | VM, Slack, model |
| `make e2e-deploy` | Deploy to two simulated Ubuntu VMs (`deploy/sim/`, SSH ports 2222/2223) and test them (~17 min). | Slack, model |
| `make status HOST=...` | Deployed commit, container states and connector health on the VM. | VM |
| `make bundle` | `dist/cinipal-bundle.tar.gz`, no `.env` inside. | — |

`make lock` rewrites the test lock. Run it only when a ticket must change a locked file, and log why (see "Autonomous build rules").

Smallest single test:

```bash
docker compose up -d --wait lgtm orders-sync
docker compose run --rm e2e demo_check.py
```

Test conventions (`docs/test-contract.md`):
- Every test script runs as `docker compose run --rm e2e <script> [args]` (profile `test`, `e2e/compose.yml`). The `e2e` service has no `depends_on`.
- Per-run settings go to both `up` and `run`: `AGENT_MODE=real|replay` (replay plays `agent/fixtures/replay-<turn>.jsonl`), `E2E_TEST_HOOKS=1` (opens `POST /test/slack-action` to fake a click), `STANDIN_INVITE_HUMAN`, `JUDGE_COOLDOWN_S` / `JUDGE_HANG_S` / `JUDGE_DAILY_CAP`.
- Exit codes: 0 pass, 1 fail, 2 environment not ready, 3 lock mismatch. A test also exits 3 if `PYTHONPATH`, `PYTHONSTARTUP` or `PYTHONHOME` is set, or a `__pycache__` folder is under `e2e/`.
- Evidence goes to `e2e/runs/<UTC>-<name>/` (git-ignored).
- `scripts/*.py` (`end_state.py`, `live_check.py`) are not locked. Run them with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/<x>.py`.

## Locked tests

`e2e/`, `agent/fixtures/` and `deploy/sim/` are locked by `e2e/LOCK.sha256` (44 files). Do not edit them. Check with `shasum -a 256 -c e2e/LOCK.sha256` (CI runs it). What the lock really covers:
- `strict_check`, `ask_check`, `runbook_check`, `scenarios_check`, `judge_check` and `deploy_check.sh` check the lock at start and exit 3. `demo_check`, `agent_check`, `happy_path` and `preflight` do not.
- In `agent/fixtures/` only `replay-investigate.jsonl` and `replay-verify.jsonl` are listed. `replay-ask.jsonl` and `replay-runbook.jsonl` came later and are not locked.
- One dispute is open: `docs/history/loop/TEST_DISPUTES.md` (A3 Loki window, hence the 7-minute spacing of `e2e-ask`).

`e2e/lib/scenarios.py` is the test oracle for the 7 kinds. No kind id may appear in `connector/` or `agent/prompt-*.md`; `tests/test_consistency.py` checks this, and that the fix lists in demo, connector, schema, prompt and oracle agree.

## Architecture

Root `docker-compose.yml` only includes each folder's `compose.yml`. Project name `cinipal` gives the network `cinipal_default`. The ports (3000 Grafana, 8080 `orders-sync`, 8090 stand-in, 8070 connector, 5432 Postgres, 3100 web app) bind to `127.0.0.1`. Only the web app has sign-in.

Flow of one incident:
1. `demo/`: `orders-sync` (also plays `payment-webhook`) and `grafana/otel-lgtm`. `POST /admin/fault/{random|<kind>}` changes metric gauges. Four Grafana rules watch them: `StalePrices` (`demo/grafana/alerting/stale-prices.yaml`) and `OrdersSyncErrors`, `OrderQueueBacklog`, `PaymentWebhookFailures` (`more-alerts.yaml`). Several kinds share one alert on purpose, so the agent must read logs.
2. `standin/`: takes the Grafana webhook at `POST /alert`. It opens a channel named `{INCIDENT_CHANNEL_PREFIX}{NNNN}-{alertname, lower case, letters and digits}` (prefix default `inc-`, hyphen included) and posts to `#incidents`. It closes incidents of archived channels. `/archive-old` archives old ones.
3. `connector/`: Slack Bolt, Socket Mode. It runs each agent turn as `docker run cinipal-agent <turn>` (`connector/app/agent.py`). All turns for one channel go through one single-worker queue (`connector/app/flow.py`). Rate-limit failures retry after 10 s, then 30 s.
4. `agent/`: Claude Code CLI (pinned version) with `--permission-mode dontAsk` and deny rules (`agent/bin/cinipal-agent`). It reads Loki and Prometheus through `cinipal-logs` / `cinipal-metrics`, and the KB volume read-only. It prints one `cinipal_result` JSON line. Each turn uses `prompt-<turn>.md` and `schema-<turn>.json`.

Web app: `control/` (FastAPI, port 3100) serves the React app in `control/web/` and browser sign-in through OIDC. How to add a page, an API call or mock data: `control/README.md`.

Agent turns:
- `investigate`: on `channel_created` for a prefix channel. Posts root cause, "Seen before" and the fix proposal with Approve / Deny. "Seen before" is counted by code from KB front matter (`connector/app/kb.py`), not by the model.
- `verify`: after Approve and a 2xx from the fix call. Resumes the session from the volume `cinipal-agent-state-<channel id>`.
- `ask` (feature A): on `@Cinipal` mention in a prefix channel. Posts "Looking...", then edits it with the answer. Needs an investigate session.
- `runbook` (feature B): only if verify says `recovered`. Posts a draft with Approve / Edit / Discard. A save writes `runbooks/<id>.md` to the KB volume, moves the old version to `runbooks/history/`, and adds an incident note. A stale draft (sha check) writes nothing.
- Judge button (feature D2, `connector/app/judge.py`): pinned message in `#incidents`. A press calls `POST /admin/fault/random` and links to the next new channel. The incident ends on resolve, archive, a failed investigate turn or the hang timeout. At the end the channel's fix buttons stop working.

Fixes: the agent picks an action name. `connector/app/messages.py` `FIX_ACTIONS` maps it to `POST /admin/fix/<path>` with one checked JSON parameter. An action not in the table gets no buttons. The call carries `X-Approved-By` (Slack user id) and `X-Proposal-Id`; missing headers give 400. The call goes through `tools/executor.py`, the only code that loads `write` secrets, and only for a proposal in state `approved`. A plugin names a credential as `$.load.<NAME>` in a header; `tools/inject.py` fills in the value when the request is sent.

### Adding a new incident kind

Change all of these:
- `demo/app/faults.py`: `KINDS`, `FIXES`, `HEALS`, `random_value`, `_start_<kind>`, `_fix_<action>`, the symptom code, `_every_fault_lines`, `_side_warning`, `history`.
- `demo/app/main.py`: a gauge, if the kind needs a new metric. A new alert rule under `demo/grafana/alerting/`, if it needs a new alert.
- `connector/app/messages.py`: `FIX_ACTIONS`.
- `agent/schema-investigate.json`: the `fix.action` enum and the component enums. `agent/prompt-investigate.md`: the action list.
- `kb/`: service card, runbook, incident notes (front matter `runbook: <id>`).
- The test oracle `e2e/lib/scenarios.py` is locked, so a new kind also needs a change there and a new lock.
- Run `make test`: `tests/test_consistency.py` names the list that is out of step.

## State

- Survives restart and `make down` (volumes):
  - `cinipal-pg`: Postgres, with `events` (read at `GET :8070/events?channel=<id>`) the append-only `audit_events`, fix proposals, and `tasks` (background work that DBOS resumes after a restart: parked fixes, runbook drafts, judge timers; read at `GET :8070/tasks`). The judge guards are in `judge_guards`. Judge tests leave them dirty; `make judge-reset` clears them.
  - `connector-data` (`/data`): `events.jsonl` (old event log, imported once into `audit_events`), and `runbook-drafts.json` and `judge-state.json` of older versions (imported once).
  - `cinipal-kb`: read-write in the connector, read-only in agents. At each start the connector copies missing files from the repo's `kb/` and refreshes files nobody edited (`.seed-hashes.json`). Files a person edited are never overwritten.
  - `standin-data`: `incidents.json`, `counter.json`.
  - `cinipal-agent-state-<channel id>`: one per incident.
- Rebuilt from the event log at start: sessions and handled mentions.
- A fix that was being sent when the connector died is never sent again: its task ends `failed` with `reconcile_required`.

## Gotchas

- Only one Socket Mode connector may run, laptop or VM. `make preflight`, `make deploy` and `make e2e-remote` stop the laptop one. A failed deploy leaves it stopped. To go back from the VM to the laptop: stop the VM connector, then `make up`.
- Prompts, schemas, fixtures and `e2e/` scripts are built into images: run `make build` after edits. `kb/` is bind-mounted into the connector as the seed (`connector/compose.yml`), so `kb/` edits reach the volume at the next connector restart, with no rebuild. Alert rule edits need `docker compose restart lgtm`.
- `make e2e-demo` rebuilds `orders-sync` but not the `e2e` image.
- Every `e2e*` target leaves test settings on (hook open, human not invited, replay). Run `make up` after it.
- When the stand-in and the connector run, `make e2e-demo` and `make e2e-agent` also open a Slack incident and run the real agent.
- Old test runs stay in Loki, and the agent cites them. Wait about 2 hours after the last test before a demo.
- Keep Grafana's admin password `admin`; the lgtm health check uses it.
- Do not set `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` in the agent. It needs bubblewrap, and `claude` does not start.
- Approve / Deny on a fix needs the approval right. Without `CINIPAL_CONTROL_URL` only the Slack users in `CINIPAL_ADMIN_SLACK_IDS` hold it, so set it in `.env` before any e2e run that clicks a button.
- When `CINIPAL_CONTROL_URL` is configured, Slack approvals (`on_click`) and `@Cinipal` mentions (`on_mention`) require a mapped `person` with `admin` or `member` role; unmapped Slack users receive an ephemeral refusal and start no investigation. For locked e2e runs with `E2E_TEST_HOOKS=1`, test Slack users can be seeded as `member` via `CINIPAL_E2E_SEED_SLACK_USERS` without editing `e2e/`.
- Other projects' containers run on this Docker (`otel-*`, `*__env-main-1`). Do not touch them.
- In Claude Code's Bash tool, `grep` skips git-ignored files. Use `command grep`.

## Autonomous build rules

This is the Cinipal repository (renamed from Nucipal on 15 Dec 2026). Work follows `docs/plan/` (PLAN.md,
TRACKER.md, tickets).
- Agents may edit any file, run any command in this repo, start Docker, and commit. Commit one ticket per commit
  on `main` after its tests pass, message `<ticket id>: <title>`. Never commit `.env` or other secrets.
- A change to a locked file (`e2e/`, `agent/fixtures/`, `deploy/sim/`) is allowed when a ticket needs it: run
  `make lock` and add a line to the tracker's activity log saying which file changed and why.
- Use only synthetic data and the test Slack workspace. Do not touch other projects' containers on this Docker.
- Agent turns and benchmarks run on the Cursor subscription (`AGENT_BACKEND=cursor`). Run benchmarks rarely and
  only on the hard subset (20 to 30 scenarios), never the whole suite.
- **Codex always runs `gpt-6-luna`** (`-m gpt-6-luna` on every `codex exec`; never the global default).
- **Codex (`AGENT_BACKEND=codex`, the ChatGPT subscription) is verification-only: never run a benchmark, an eval
  suite, `make gate` or a multi-scenario agent run on it.** Allowed: `make preflight`, `make e2e-agent`, one
  single-incident run. The repo hook `.claude/hooks/no_codex_benchmark.py` blocks the rest; do not disable it.
