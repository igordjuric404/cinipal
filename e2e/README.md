# e2e: happy-path test and preflight checks

Written from `docs/build-spec.md` (section 6) only. Status: **not run yet**.

## Commands

Run from the repo root. The service `e2e` has the profile `test`; `docker compose run` starts it anyway.

| What | Command |
|---|---|
| Rung 1, demo system (checks 1 and 11, direct fix call) | `docker compose run --rm e2e demo_check.py` |
| Rung 2, agent alone (checks 6 and 7 on the JSON result) | `docker compose run --rm e2e agent_check.py` |
| Rung 3, plumbing | `docker compose run --rm e2e happy_path.py --agent replay --click inject` |
| Rung 4, full | `docker compose run --rm e2e happy_path.py --agent real --click inject` |
| Rung 5, real click | `docker compose run --rm e2e happy_path.py --agent real --click wait` |
| Preflight, in Docker | `docker compose run --rm e2e preflight.py` (add `--click` for check 4) |
| Preflight, on the host | `pip install -r e2e/requirements.txt`, then `python3 e2e/preflight.py` (add `--click`) |

Before you run:

- `LOKI_URL` and `PROM_URL` must be in `.env` (values from `demo/README.md`). Without them the test stops in step 0.
- `--click inject` needs `E2E_TEST_HOOKS=1` for the connector.
- The connector must run with the same `AGENT_MODE` as `--agent`. The test prints a warning when the env differs.
- Preflight check 3 opens its own Socket Mode connection. Stop the connector first (only one connection at a time). The check fails if the connector runs.
- Preflight check 7 (SSH to `nucipal-vm`) works only on the host. In Docker it is skipped.

## Exit codes

| Code | `happy_path.py`, `demo_check.py`, `agent_check.py` | `preflight.py` |
|---|---|---|
| 0 | All checks passed. | All required checks passed. |
| 1 | A check failed. The test collects the evidence and stops at the first failure. | A required check failed. |
| 2 | The environment was not ready (step 0, or the fault call failed). | not used |

## Output

One line per check: number, status (`PASS`, `FAIL`, `SKIPPED`), name, measured seconds, limit, note.
With `--agent replay`, checks 6 and 7 are `SKIPPED`.

Evidence folder: `e2e/runs/<UTC time>-<agent>-<click>/` with `result.json`, `slack-messages.json`,
`events.json`, `agent-result.json`, `alert-states.json`, `summary.md`. Every file goes through a token
scrubber. Rungs 1 and 2 write `runs/<UTC time>-demo/` and `runs/<UTC time>-agent-real/`.

Preflight check 4 saves the real click payload, without tokens, to `e2e/fixtures/real-block-actions.json`.
When this file exists, `--click inject` uses it as the base shape of the injected payload.

## Files

- `happy_path.py`: step 0, step 1, the 12 checks, the click.
- `demo_check.py`: rung 1. `agent_check.py`: rung 2. `preflight.py`: the 8 preflight checks.
- `lib/slack.py`: `auth.test` domain guard (also stops on a Tenderly workspace), Slack reads 3 seconds apart, `ratelimited` handling.
- `lib/grafana.py`: alert state from `GET /api/prometheus/grafana/api/v1/rules` (anonymous Viewer).
- `lib/loki.py`: exact excerpt search with `GET /loki/api/v1/query_range`.
- `lib/services.py`: connector event log, stand-in list, health. `lib/diagnosis.py`: checks 6 and 7.
- `lib/report.py`: check lines and the evidence folder. `lib/config.py`: settings, `.env` loader, token scrubber.

## Choices where the spec is open

- Check 6 needs the `investigate` JSON. The spec does not say where the test finds it in a full run. The test looks for an object with a `root_cause` dict in the event log data, then in the root cause message metadata (`event_payload`). If neither holds it, check 6 fails with that reason.
- Check 7: the run window is from 5 s before the fault to now. Each log excerpt must be at least 8 characters, and Loki must return a line that holds it exactly (search over `{service_name=~".+"}`).
- Check 8: action and target come from the `fix_proposed` event data when it has them; else the message text must hold `rebuild_price_cache` and `orders-sync`.
- Check 10 also checks `fix_approved.data.click_source` (`test-hook` for inject, `slack` for wait).
- Check 12 also checks that the ten happy-path events are in the spec order. The recovery message must show at least two numbers (before and after).
- The click time for `--click wait` is the `fix_approved` event time.
