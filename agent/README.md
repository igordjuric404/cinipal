# Cinipal Agent Image

One ephemeral container runs one incident turn (`investigate`, `verify`, `ask`, or `runbook`) and emits a single normalized `cinipal_result` JSON line on stdout.

## Backends

Select with `AGENT_BACKEND`:

- `cursor` (default in `.env.example`): runs `cursor-agent -p --output-format stream-json --model "$AGENT_MODEL" --workspace /kb` (and `--resume <session_id>` on follow-up turns) authenticated via `CURSOR_API_KEY`.
  - Recommended models: `composer-1` (fast default) and `grok-code-fast-1` (hard subset / evals).
- `claude`: runs `claude -p --output-format stream-json` authenticated via `CLAUDE_CODE_OAUTH_TOKEN` (subscription only; API keys rejected).
- `codex`: verification-only (`gpt-6-luna`, 30 turns/day cap, evals refused with exit 3).

## Helpers

- `cinipal-logs '<LogQL>' [--since 1h] [--limit 200]`: read-only Loki queries.
- `cinipal-metrics '<PromQL>' [--since 1h]`: read-only Prometheus queries.
- `cinipal-knowledge search '<query>' [--limit 5]`: read-only knowledge search through the connector; returns path, title and snippet only, never full documents.
- `cinipal-knowledge skill <name>`: read-only skill activation; returns only the `SKILL.md` body (maximum 20,000 characters, with a truncation marker), never supporting files.

## Knowledge Search-First Behaviour

The investigate turn first sees a discovery block of skill names and descriptions (at most 200), loads a matching skill body with `cinipal-knowledge skill`, and then searches knowledge before reading runbook files: `cinipal-knowledge search` is the first retrieval tool. With the `claude` backend it runs with `Bash,Read` only (no Grep or Glob); later turns keep `Bash,Read,Grep,Glob` and all backends may read `/kb` within the read-only container boundary.

## Cursor CLI Read-Only Defense in Depth (M13-07)

1. **CLI permission config (`agent/cursor-cli-config.json` -> `/home/agent/.cursor/cli-config.json`):**
   - `permissions.allow`: `Shell(cinipal-logs)`, `Shell(cinipal-metrics)`, `Shell(cinipal-knowledge)`, `Read(/kb/**)` only.
   - `permissions.deny`: `Write(**)`, `Edit(**)`, `Delete(**)`, `Shell(*)`, `Read(/proc/**)`, `Read(/state/**)`, and env/network/interpreter commands.
   - Always runs without `--force`.
2. **Container boundary (`connector/app/agent.py`):**
   - `--read-only` root filesystem with `--tmpfs /tmp:rw,noexec,nosuid,size=64m`.
   - `--cap-drop=ALL` and `--security-opt=no-new-privileges`.
   - Knowledge base mounted read-only (`/kb:ro`); non-root `USER agent`.
   - No Docker socket, no Slack credentials, no fix-endpoint credentials.

## Structured Output & Repair

Because `cursor-agent` has no `--json-schema` flag, `cinipal-agent` appends `agent/schema-<turn>.json` to the prompt, extracts the last JSON object from the final assistant message via `cinipal-cursor-validate`, and validates it with `jsonschema`. On validation failure, `cinipal-agent` resumes the same Cursor chat once (`--resume <session_id>`) with the validation error; if the repaired output still fails validation, it emits `{"type": "cinipal_result", "ok": false, "backend": "cursor", "error": "..."}`.
