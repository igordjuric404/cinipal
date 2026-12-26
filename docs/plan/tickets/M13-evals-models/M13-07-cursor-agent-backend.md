---
id: M13-07
title: Cursor CLI agent backend (composer and grok models)
epic: M13
priority: P0
status: done
size: M
depends_on: [M13-08]
reqs: []
---

## Goal

Let every agent turn (investigate, verify, ask, runbook) run on the Cursor CLI instead of Claude Code, chosen by
`AGENT_BACKEND=cursor|claude`, so Cinipal works on a Cursor subscription today. Claude Code stays as the second
backend. Owner decision D2 (2026-12-15).

## Current state

- `agent/Dockerfile` installs a pinned Claude Code CLI. `agent/bin/cinipal-agent` runs `claude -p` with
  `--permission-mode dontAsk`, deny rules and `--output-format stream-json`, then prints one `nucipal_result`
  (now `cinipal_result`) line built from the stream's `system/init` and `result` lines.
- `finish()` rejects runs whose `apiKeySource` is an API key: only a Claude subscription token is accepted.
- `connector/app/agent.py` passes `CLAUDE_CODE_OAUTH_TOKEN` into `docker run`; `connector/app/flow.py` reads the
  stream lines for status updates and the session id for resume (`verify`, `ask`, `runbook`).
- The Cursor CLI on the host is `cursor-agent` (version 2026.01.23): `-p/--print`, `--output-format
  text|json|stream-json`, `--model`, `--force`, `--resume <chatId>`, `--workspace`, `--mode plan|ask`, auth by
  `CURSOR_API_KEY` or `--api-key`. Models are listed by `cursor-agent models` (needs the key).

## Scope

- `agent/Dockerfile`: install the Cursor CLI next to Claude Code (official install script, version pinned by an
  `ARG CURSOR_CLI_VERSION`); both binaries on `PATH`. Image stays non-root.
- Add `run_cursor` to the backend layer from M13-08 (`AGENT_BACKEND=cursor`). `run_cursor` calls
  `cursor-agent -p --output-format stream-json --model "$AGENT_MODEL" --workspace /kb [--resume <session>]`
  with the turn prompt and input on stdin or as the prompt argument.
- Read-only, defence in depth (the CLI's own rules are not trusted alone):
  - Find the installed CLI's permission config (project `.cursor/cli.json` or `~/.cursor/cli-config.json`,
    `permissions.allow` / `permissions.deny` with `Shell(...)`, `Read(...)`, `Write(...)`). Verify the format
    against the installed version with a test turn; write the result in `agent/README.md`.
  - Allow only `Shell(cinipal-logs)`, `Shell(cinipal-metrics)` and reads under `/kb`; deny every write and every
    other shell command. If the CLI cannot express this, run without `--force` and in `--mode ask`, and expose
    the two helpers through a read-only MCP server instead.
  - The container itself enforces it whatever the CLI does: read-only root filesystem (`--read-only`, tmpfs for
    the CLI's own state dir), KB mounted `:ro`, no Docker socket, no Slack or fix credentials, network limited to
    the telemetry stack and the model API.
- Structured output: Cursor has no JSON-schema flag. Put the schema in the prompt, take the last JSON object of
  the final assistant message, and validate it in the entry script with the same schema file
  (`agent/schema-<turn>.json`, Python `jsonschema` in the image). On a validation error, resume the same chat
  once with the error text; then fail with a `cinipal_result` `ok:false`.
- Normalise the Cursor stream to what `flow.py` reads: map its init/session id to `session_id`, tool calls to
  status lines, the final message to `result`. Keep the `cinipal_result` contract unchanged so the connector
  needs no backend-specific code. Record `backend` and `model` in it.
- Keep the subscription guard for Claude only. For Cursor, `CURSOR_API_KEY` is the subscription credential.
- `connector/app/agent.py`: pass `AGENT_BACKEND`, `AGENT_MODEL` and `CURSOR_API_KEY` to `docker run` (never log
  them; extend `messages.redact` with the Cursor key format and the env var name).
- `make preflight`: when the backend is cursor, check the key with `cursor-agent status` (or a one-line print
  run with a small model) and list the models.
- Replay mode (`AGENT_MODE=replay`) stays backend-independent.

## Acceptance criteria

- [ ] With `AGENT_BACKEND=cursor` and a valid key, `make e2e-agent` produces a valid investigate result.
- [ ] `verify`, `ask` and `runbook` resume the investigate chat on Cursor (`--resume`) and keep context.
- [ ] A turn that tries to write a file or run another shell command is refused, shown by a unit test of the
  permission config and one live check (`scripts/agent_readonly_check.py`).
- [ ] The container runs with a read-only root filesystem and no credentials other than the model key.
- [ ] An answer that breaks the schema gets one repair attempt, then `ok:false` with the validation error.
- [ ] `AGENT_BACKEND=claude` behaves exactly as before (replay fixtures pass unchanged).
- [ ] The Cursor key never appears in logs, Slack messages or evidence (redaction test).
- [ ] `AGENT_MODEL` selects the model; `composer` and `grok` model ids are documented in `.env.example`.

## Tests

- Unit (`tests/`): backend selection, stream normalisation from recorded Cursor `stream-json` lines (record a
  real run into `tests/fixtures/cursor-stream-*.jsonl`), schema repair path, redaction of the key.
- Live (unlocked `scripts/agent_readonly_check.py`): read-only refusal on the real CLI.
- `make e2e-agent` once with Cursor. Locked replay tests unchanged.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| — | Owner decision D2: agent turns run on the Cursor subscription; Claude Code kept as a backend. | — |

## Notes

- Waits for the owner's Cursor key (billing issue on 2026-12-15). Build it against recorded streams; verify live once the key is in `.env`.

- Claude Code cannot use a Cursor token; the two backends need their own credentials.
- Benchmarks (M13-02 to M13-04) run the hard subset of 20–30 scenarios with `composer` and `grok` models, rarely.
