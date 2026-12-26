---
id: M13-08
title: Agent backend layer and Codex backend for verification only (enforced)
epic: M13
priority: P0
status: done
size: M
depends_on: []
reqs: []
---

## Goal

Split the agent entry script into pluggable backends (`claude`, `codex`, `cursor`) and add the **Codex CLI**
backend (ChatGPT subscription) so model calls can be verified tonight, while the Cursor key is not available.
Codex is for **verification only**: it must be impossible to run a benchmark or an eval suite on it. Codex always
runs the model **`gpt-6-luna`** (Luna). Owner rules, 2026-12-15.

## Current state

- `agent/bin/cinipal-agent` runs only `claude -p` (stream-json, deny rules, `cinipal_result` line).
- Host: `codex-cli 0.177.4`, logged in with ChatGPT; the account's models include `gpt-6-luna` (checked: a smoke
  call with `-m gpt-6-luna` returned valid JSON, about 15k tokens). The host's global default is `gpt-6.2-sol`, so
  always pass `-m` (`codex login status`), auth in `~/.codex/auth.json`.
  `codex exec` supports `--json` (JSONL events), `--output-schema <file>` (validated final JSON),
  `-o/--output-last-message <file>`, `-s/--sandbox read-only`, `-m/--model`, `--ephemeral`,
  `--skip-git-repo-check`, `-C/--cd`. A smoke call with a schema returned valid JSON (about 16.7k tokens even for
  a one-line prompt: the CLI's own context is large, so every call is expensive).
- `.claude/hooks/no_codex_benchmark.py` (repo hook for the build agent) already blocks benchmark and eval
  commands while Codex is the backend. Tested in `tests/test_codex_guard_hook.py`.

## Scope

- **Backend layer** in `agent/bin/cinipal-agent`: `AGENT_BACKEND=claude|codex|cursor`, one function per backend,
  one shared `finish()` that prints the same `cinipal_result` line (add `backend`, `model`). `flow.py` and the
  replay mode do not change.
- **Codex backend**: install `@openai/codex` (pinned) in `agent/Dockerfile`. The model is fixed in code to
  `gpt-6-luna` (constant `CODEX_MODEL` in the entry script); `AGENT_MODEL` is ignored for Codex and a different
  value is logged as ignored. Run
  `codex exec -m gpt-6-luna --json --ephemeral --skip-git-repo-check -s read-only -C /kb --output-schema /opt/cinipal/schema-<turn>.json -o /tmp/out.json`
  with the prompt and input. The helpers `cinipal-logs` / `cinipal-metrics` must be callable in the read-only
  sandbox; check it, and if the sandbox blocks network, expose them through an MCP server config for Codex
  instead. Session resume for verify/ask/runbook: `codex exec resume <session id>` if the CLI supports it,
  otherwise pass the investigate result in the input and say so in `agent/README.md`.
- **Auth inside the container**: copy (do not mount) the host's `~/.codex/auth.json` into a per-turn temp
  `CODEX_HOME` owned by the container user, deleted after the turn; never into an image, a log or evidence.
  Mount only that one file, read-only, into `connector`, which makes the per-turn copy. Document the risk that a
  token refresh inside a turn is not written back.
- **Enforcement, in code** (not only in docs):
  1. `connector/app/backends.py`: a table `BACKENDS = {"claude": {...}, "codex": {"verify_only": True, "daily_turn_cap": 30}, "cursor": {...}}`.
  2. The eval / benchmark harness (M13-02 onward, and any `scripts/*eval*`) calls `assert_eval_allowed(backend)`
     first; for a `verify_only` backend it exits with code 3 and the message "Codex is verification-only: no
     benchmarks". There is no flag or env var that overrides it.
  3. `make e2e-scenarios PHASE=agent|all` and `make gate` refuse when `AGENT_BACKEND=codex` (a check in the
     make target and in the script).
  4. A turn counter for Codex in the connector data volume (`/data/backend-usage.json`, per UTC day). At the cap the
     connector refuses new Codex turns and posts why; the cap is in code, not in `.env`.
  5. Allowed with Codex: `make preflight`, `make e2e-agent` (one investigate turn), `make e2e AGENT=real` (one
     incident), one manual `make incident`. That is "a single incident".
- `make preflight`: for codex, run one schema-checked smoke call (as above) and report the model.
- Redaction: add the Codex auth token formats to `messages.redact`.

## Acceptance criteria

- [ ] `AGENT_BACKEND=codex make e2e-agent` produces a schema-valid investigate result, and the result line says `model: gpt-6-luna`.
- [ ] Every Codex run uses `gpt-6-luna` whatever `AGENT_MODEL` or `~/.codex/config.toml` say (unit test of the built command line).
- [ ] `verify` and `ask` work on Codex (resume, or input carry-over, documented).
- [ ] The agent stays read-only on Codex: a write attempt fails (live check in `scripts/agent_readonly_check.py`).
- [ ] `assert_eval_allowed("codex")` exits 3; a unit test proves there is no override path (env, flag, config).
- [ ] `make e2e-scenarios PHASE=agent` and `make gate` refuse with Codex (unit test of the make guard script).
- [ ] The 31st Codex turn of a day is refused and the refusal is visible in Slack (unit test with a fake clock).
- [ ] `AGENT_BACKEND=claude` and replay mode behave exactly as before.
- [ ] No Codex token in logs, Slack, evidence or images (redaction test, `docker history` check).

## Tests

- Unit: backend selection, `assert_eval_allowed`, the daily cap with a fake clock, Codex JSONL normalisation from a
  recorded run (`tests/fixtures/codex-stream-*.jsonl`), redaction.
- Live: one `make e2e-agent` with Codex. **No eval or benchmark run with Codex, ever.**

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| — | Owner rule 2026-12-15: Codex only verifies that model calls work; no benchmarking on Codex. | — |

## Notes

- M13-07 (Cursor backend) builds on this backend layer.
- Every Codex call is expensive (large CLI context); keep verification runs to a handful a night.
