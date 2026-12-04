# agent

Image `nucipal-agent:latest`. One container runs one incident turn of headless
Claude Code (`claude -p`). Contract: `docs/build-spec.md`, section 4.4.

Status: runs (the e2e tests start it for every turn). Turns: `investigate`, `verify`, `ask`, `runbook`.
Setup and commands: `README.md` and `CLAUDE.md` at the repo root. The notes below date from 28 Nov 2026.

## Files

| File | What it is |
|---|---|
| `Dockerfile` | Build context is the repo root. `/kb` stays empty: the connector mounts the volume `nucipal-kb` there, read-only. |
| `Dockerfile.dockerignore` | Sends only `kb/` and `agent/` to the build, so `.env` stays out. |
| `bin/nucipal-agent` | Entry script. Argument `investigate` or `verify`, input JSON on stdin. |
| `bin/nucipal-logs` | `nucipal-logs '<LogQL>' [--since 1h] [--limit 200]`. GET to `LOKI_URL`. |
| `bin/nucipal-metrics` | `nucipal-metrics '<PromQL>' [--since 1h]`. GET to `PROM_URL`. |
| `prompt-*.md` | The prompt of each turn. The input JSON is added below it. |
| `schema-*.json` | The `--json-schema` of each turn. |
| `fixtures/replay-*.jsonl` | Recorded stream for `AGENT_MODE=replay`. |
| `compose.yml` | Build-only service `agent-image` (profile `build`). |

## Build

Run from the repo root:

```bash
docker compose -f agent/compose.yml --profile build build agent-image
```

## Run one turn by hand

Run from the repo root. The demo stack must run, so the network `nucipal_default` exists.
`LOKI_URL` and `PROM_URL` come from `demo/README.md`. The values below are a guess
for the `grafana/otel-lgtm` image.

```bash
set -a; . ./.env; set +a
export LOKI_URL=http://lgtm:3100 PROM_URL=http://lgtm:9090 GRAFANA_URL=http://lgtm:3000
```

Investigate:

```bash
echo '{"incident_id":"CTEST01","channel_name":"inc-1129-140210-stale-prices","alert_text":"[FIRING] StalePrices service=orders-sync severity=critical value=0.78","started_at":"2026-11-29T14:02:10Z"}' \
| docker run --rm -i --name nucipal-agent-CTEST01-investigate --network nucipal_default \
    -e CLAUDE_CODE_OAUTH_TOKEN -e AGENT_MODEL -e AGENT_MODE -e LOKI_URL -e PROM_URL -e GRAFANA_URL \
    -v nucipal-agent-state-CTEST01:/state \
    nucipal-agent:latest investigate | tee /tmp/investigate.jsonl
```

Verify (same volume, session id from the last line of the investigate turn):

```bash
SID=$(tail -n 1 /tmp/investigate.jsonl | jq -r .session_id)
echo "{\"incident_id\":\"CTEST01\",\"session_id\":\"$SID\",\"fix\":{\"action\":\"rebuild_price_cache\",\"executed_at\":\"$(date -u +%FT%TZ)\",\"approved_by\":\"U0TEST\"}}" \
| docker run --rm -i --name nucipal-agent-CTEST01-verify --network nucipal_default \
    -e CLAUDE_CODE_OAUTH_TOKEN -e AGENT_MODEL -e AGENT_MODE -e LOKI_URL -e PROM_URL -e GRAFANA_URL \
    -v nucipal-agent-state-CTEST01:/state \
    nucipal-agent:latest verify
```

Replay: set `AGENT_MODE=replay`. No token and no network are needed.

## What the entry script does

1. Reads the input JSON from stdin.
2. `AGENT_MODE=replay`: prints `fixtures/replay-<turn>.jsonl` line by line, 0.5 s apart.
3. Otherwise: unsets `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN`, sets
   `CLAUDE_CONFIG_DIR=/state/claude`, works in `/kb`, and runs:
   `claude -p --output-format stream-json --verbose --model $AGENT_MODEL --permission-mode dontAsk --tools "Bash,Read,Grep,Glob" --allowedTools "Bash(nucipal-logs *)" "Bash(nucipal-metrics *)" "Read(//kb/**)" --json-schema <schema>`
   plus `--session-id <new uuid>` (investigate) or `--resume <session_id>` (verify).
   Never `--bare`. The prompt goes in on stdin. Time limit 300 s.
4. Passes every stream line through to stdout.
5. Prints one last line, `nucipal_result`, built from the `result` line's
   `structured_output`. On any failure: `{"type":"nucipal_result","ok":false,"error":"..."}`.
   It also fails if the `init` line shows `apiKeySource` = `ANTHROPIC_API_KEY` or `apiKeyHelper`.

## Checked in the docs on 28 Nov 2026

- Structured output: with `--json-schema`, the answer is in the field `structured_output`
  of the `result` message (`type: "result"`, `subtype: "success"`). The field is missing if
  the run ends without a valid answer; error subtypes include `error_max_structured_output_retries`.
  Sources: https://code.claude.com/docs/en/headless.md ("Get structured output"),
  https://code.claude.com/docs/en/agent-sdk/typescript.md (`SDKResultMessage`).
  Stream-json find the result "by `type`", and use the last one.
- Init line: `type: "system"`, `subtype: "init"`, first in the stream. Its field `apiKeySource`
  says where the key came from. Values: `ANTHROPIC_API_KEY`, `apiKeyHelper`, `/login managed key`,
  `none`, `user`, `project`, `org`, `temporary`, `oauth`. Source: agent-sdk/typescript.md.
- Install on Linux: `curl -fsSL https://claude.ai/install.sh | bash`, per user, launcher at
  `~/.local/bin/claude`. `DISABLE_AUTOUPDATER=1` stops background updates.
  Source: https://code.claude.com/docs/en/setup.md.
- Allow rules: `Bash(cmd *)`; the space before `*` matters. Bash rules match the command
  text only. `Grep(path)` and `Glob(path)` rules do not match; a `Read(path)` rule covers them.
  `//path` is an absolute path. In `dontAsk`, reads in the working folder and allow-listed
  calls run; all else is denied. Sources: https://code.claude.com/docs/en/permissions.md, headless.md.
- `--bare` does not read `CLAUDE_CODE_OAUTH_TOKEN` (headless.md).

## Open points

- Seen on 28 Nov (Claude Code 2.1.332): a `CLAUDE_CODE_OAUTH_TOKEN` run shows `apiKeySource: "none"`.
  The script accepts every value except `ANTHROPIC_API_KEY` and `apiKeyHelper`. The fixture uses `none`.
- `--json-schema` refuses a schema with `"$schema": ".../draft/2020-12/schema"`. The schema files
  have no `$schema`, `$defs` or `$ref` now (the component enum is written out). `anyOf` and `const` work.
- The built-in read-only commands (`cat`, `ls`, `grep`) still run without an allow rule.
  The token is in the container's environment. The prompt does not ask for it, but this is not a hard wall.
- `LOKI_URL` and `PROM_URL` must be the base URL. The helpers add `/loki/api/v1/query_range`
  and `/api/v1/query_range`.
