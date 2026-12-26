# Cinipal

An AI SRE agent that works in Slack. When an alert fires, Cinipal investigates the logs
and metrics, posts the root cause, and proposes a fix with **Approve / Deny** buttons.
After a person approves, it runs the fix, checks that the service recovered, answers
`@Cinipal` questions in the incident channel and drafts a runbook for the knowledge base.

This repo holds the agent and a full demo world around it: a fake shop service with
injectable faults, a Grafana/Loki/Prometheus stack with alert rules, and a stand-in for an
incident tool that opens one Slack channel per incident.

```
fault ─▶ orders-sync (demo/) ─▶ Grafana alert ─▶ stand-in (standin/) opens #inc-0001-…
                                                        │
                Slack ◀── connector (connector/) ◀──────┘ channel_created
                              │ docker run, one container per turn
                              ▼
                         agent (agent/): Claude Code, reads Loki/Prometheus and kb/
```

| Folder | What |
|---|---|
| `demo/` | `orders-sync` (FastAPI and OpenTelemetry) with fault injection, plus the `grafana/otel-lgtm` stack and its alert rules |
| `standin/` | Takes Grafana's webhook and opens the incident channel (plays incident.io) |
| `connector/` | The Slack app (Bolt, Socket Mode). It runs each agent turn as a `docker run` |
| `agent/` | The Claude Code CLI image: one prompt and one JSON schema per turn |
| `kb/` | The knowledge-base seed: service cards, runbooks, incident notes ([docs/knowledge-base.md](docs/knowledge-base.md)) |
| `slack/` | Manifests of the two Slack apps |
| `tests/` | Fast unit tests (`make test`) |
| `e2e/` | End-to-end tests (locked, see `CLAUDE.md`) |
| `deploy/` | Deploy to a VM over SSH ([docs/deploy.md](docs/deploy.md)) |
| `scripts/` | Live checks against a running stack |
| `docs/` | Spec, deploy, Slack message design, test contracts. `docs/history/` is the hackathon record |

`CLAUDE.md` is the detailed reference for the architecture, state, gotchas and every command.
It is kept current; read it before you change code. Changes to the development setup are logged in
[docs/DEV-CHANGES.md](docs/DEV-CHANGES.md).

## What you need

- Docker with Compose v2 (Docker Desktop on a Mac). The VM guide sizes a host at 4 CPUs and 8 GB of memory.
- `make`, `bash`, `curl`, `git`. Also `ssh` if you deploy to a VM.
- A Slack workspace where you can install apps. Use a test workspace; every program checks its name.
- A Claude subscription and the Claude Code CLI on the host, only to create the token once
  (`curl -fsSL https://claude.ai/install.sh | bash`).

Nothing else is installed on the host. All Python runs in containers.

## Set up from zero

1. **Create the two Slack apps from their manifests.** In <https://api.slack.com/apps>, click
   *Create New App → From a manifest*, pick your workspace and paste the file:
   - `slack/cinipal.manifest.yaml` → the app **Cinipal** (Socket Mode on).
   - `slack/incident-tool-standin.manifest.yaml` → the app **Incident Tool (stand-in)**.
2. **Install both apps** to the workspace (*Install App*). Copy each **Bot User OAuth Token** (`xoxb-…`).
3. **Create Cinipal's app-level token.** In the Cinipal app: *Basic Information → App-Level Tokens →
   Generate*, with the scope `connections:write`. Copy it (`xapp-…`). Socket Mode needs it.
4. **Create the Cursor API key** in the Cursor dashboard (Integrations → User API keys). Agent turns run on the
   Cursor CLI (`AGENT_BACKEND=cursor`). Claude Code is the optional second backend (`claude setup-token`).
5. **Fill in `.env`:** `cp .env.example .env`, then set:

   | Key | Value |
   |---|---|
   | `SLACK_TEAM_DOMAIN` | the workspace name in its URL (`<this>.slack.com`) |
   | `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN` | Cinipal's bot token and app-level token |
   | `STANDIN_SLACK_BOT_TOKEN` | the stand-in's bot token |
   | `CURSOR_API_KEY` | from step 4 |
   | `CINIPAL_KEK_FILE` | Path to a base64-encoded 32-byte key file outside the repo. For Linux, use group 1000 and mode 0640. See [deployment key provisioning](docs/deploy.md). |
   | `CINIPAL_ADMIN_SLACK_IDS` | your Slack user ID; only the people listed here can Approve or Deny a fix |

   The other keys have working defaults (commented out in `.env.example`).
6. **Check model configuration:** Run `make build` and then `make check-model-config`. For a Claude-backed demo,
   `make preflight` also runs the live Slack and Claude checks.
7. **Start:** `make up`. The stand-in creates `#incidents` if it does not exist.
   Grafana: <http://localhost:3000> (admin / admin).
8. **Try it:** `make incident`. A channel `#inc-0001-…` opens, and Cinipal posts a root cause and a fix
   proposal within a few minutes. Click Approve. `make reset` clears every fault.

Only one Cinipal connector may be connected to Slack at a time (laptop or VM). See `CLAUDE.md`, "Gotchas".

### Refresh Slack skill commands

After publishing a skill, generate an updated manifest from the running connector. Run this
with Python and PyYAML installed, and with the connector's `SKILLS_API_KEY` in your environment:

```sh
python3 scripts/slack_skill_manifest.py > /tmp/cinipal.manifest.yaml
```

If your app uses a customized base manifest, pass it with `--manifest PATH`. In
<https://api.slack.com/apps>, open Cinipal's **App Manifest**, paste the generated YAML, and
save. No connector restart is needed. `/cinipal` remains reserved for the app. In the test
workspace, type `/<skill-name> [input]` in a channel where Cinipal can post. Slack does not
deliver custom slash commands from message threads, so the answer normally appears in the
channel where the command was invoked.

To check the live path, run `python3 scripts/slash_check.py CHANNEL_ID SKILL_NAME` and
invoke that skill in the test workspace when prompted. The check waits for a new Slack answer
with the skill attribution and needs the test workspace's `SLACK_TEAM_DOMAIN` and
`SLACK_BOT_TOKEN` in the environment.

## Everyday commands

`make help` lists every target. The ones you need most:

| Command | What | Needs |
|---|---|---|
| `make test` | Unit tests, about 1 s | Docker only |
| `make lint` | ruff and shellcheck | Docker only |
| `make e2e-demo` | fault → alert → direct fix → alert clears | Docker only |
| `make up` / `make down` / `make logs` | Start / stop / logs | Slack (for `up`) |
| `make incident [SCENARIO=<kind>]`, `make reset` | Start a fake incident / clear faults | Slack, Claude |
| `make demo-ready` | Clean demo state after tests | Slack |
| `make gate` | Every check in order before a deploy or demo | Slack, Claude |
| `make deploy HOST=…`, `make status HOST=…` | Deploy to / check a VM | SSH |

## Tests

Three levels, from cheap to expensive:

1. **Unit and consistency tests** (`tests/`, `make test`). Runs offline without an `.env` file and can take several minutes.
   `tests/test_consistency.py` fails when the incident kinds and fix lists in the demo, connector,
   agent schema, prompt and test oracle drift apart. Run this after every change.
2. **Hermetic e2e** (`make e2e-demo`, `make e2e-scenarios-hermetic`). Docker only, with a `.env`
   that may hold empty tokens.
3. **Slack and Claude e2e** (`make e2e-strict`, `e2e-ask`, `e2e-runbook`, `e2e-judges`, `e2e-scenarios`,
   or all of them with `make gate`). These post in the test workspace and real agent runs cost
   model usage. Every `e2e*` target leaves test settings on; run `make demo-ready` afterwards.

**CI** (`.github/workflows/ci.yml`) runs levels 1 and 2 (`make lint`, `make test`, the lock check,
building every image and `make e2e-demo`) on every push, except a push that changes only files those
checks never read (the `paths-ignore` list in the workflow). Level 3 is manual on purpose: a CI run
would open a second Socket Mode connection and take the live bot offline. Running it in CI would
need a separate test Slack workspace.

## Working on the code

- Branch from `main`, keep changes small, and run `make test` and `make lint` before you push.
- Prompts, schemas, fixtures and `e2e/` scripts are built into images: run `make build` after you edit them.
  `kb/` edits reach the knowledge base at the next connector restart.
- `e2e/`, `agent/fixtures/` and `deploy/sim/` are locked by `e2e/LOCK.sha256`. See `CLAUDE.md`, "Locked tests".
- Adding an incident kind touches several files; the checklist is in `CLAUDE.md`, "Adding a new incident kind".
