# Loop state

Read this first on each turn. Update it at the end of each turn.

Spec: `docs/build-spec.md` (frozen). Loop rules: `build-loop.md` in the private research folder.

## Now

### NIGHT BUILD (started Sun 29 Nov, 00:25). The plan is `docs/night-plan.md`; Milan approved it.
- Order: tests (all, locked) → D1 deploy → A ask → B runbook → C scenarios → D2 judge button → final regression → report. Freeze at 12:00.
- Heartbeat cron at minutes 4, 19, 34, 49. `caffeinate` runs 16 h from 00:25.
- Branch per feature (`feat-<x>`), fast-forward into `mvp` only when its gate is green. No push.
- Step log (update after each step):
  - 00:25 setup done (commit `6cd5f4e`).
  - 00:35 two test writers running in parallel (files only, no Docker): part 1 = shared helpers, `strict_check.py`, `ask_check.py`, `runbook_check.py`, `e2e/mk/tests-ab.mk`, `e2e/lock.sh`; part 2 = `lib/scenarios.py`, `scenarios_check.py`, `judge_check.py`, `deploy_check.sh`, `deploy/sim/`, `e2e/mk/tests-cd.mk`. Next: red-team review, red runs, lock, commit.
  - 01:25 both writers done. Decisions: strict s4 bans kind ids and fault paths, not action names (a full action list in the prompt is a menu, not the answer); judge test cooldown 60 s (Slack read gap). Two red-team reviewers running (part 1, part 2).
  - 01:50 both reviews in (12 + 13 problems; 4 cheat paths each, mainly: lock gaps, session files not tied to real containers, env prefix wildcards, leak paths through labels/metrics/tool results, deploy checks passable from the laptop). Both writers are applying the fixes. Decisions: a non-dry `/admin/fault/random` returns only `{"started": true}`; the judge restart check runs in cooldown 1; C and D2 use the hardened helpers. Contracts go to `docs/test-contract.md` (strict, A, B) and `docs/test-contract-cd.md` (C, D).
  - 02:25 red runs part 1 done, all red at the expected feature check: strict real red only on s5 (connector holds the stand-in token; D1 fixes it), strict replay red on s2+, ask red A1, runbook red B1.2, discard red B3.2. Real session file: `/state/claude/projects/-kb/<uuid>.jsonl`, shared by investigate+verify. Part 2 decisions accepted: judge cooldown 120 s, leak-mode hang 600 s. Part 2 red runs running now.
  - 02:20 note: other containers on this Docker (about 59 of them: `otel-60f42ae0dd2f-*`, the OpenTelemetry demo shop, and `*__env-main-1`) were started by something outside this session. Not ours: do not touch them. They use random high ports (no clash with 3000/8070/8080/8090) but share CPU and memory.
  - 02:55 part 2 red runs done, all red at the expected check: scenarios-demo G1 (3 alert rules missing), scenarios agent check 0 (`/admin/state` 404), judges step 0 (no JUDGE_* env, exit 2 accepted), deploy check 2 (no deploy rule; sim VMs 1 and 2 came up with SSH). The writer went silent for 60 min after its runs; I stopped it.
  - 02:55 TESTS LOCKED: commit `0b0df56` on `mvp`, 44 files in `e2e/LOCK.sha256`. sha256 of the lock file: `8add3f0c…91ae62` (full value also kept outside the repo in the session scratchpad). Gate rule: `git diff --exit-code 0b0df56 -- e2e deploy/sim` must be empty; in `agent/fixtures/` new files are allowed, locked files must not change.
  - 02:56 D1 builder running on branch `feat-d1`.
  - 03:00 A builder running in its own git worktree (branch `feat-a` from `0b0df56`), code only, no Docker. It waits for a "phase 2" message after D1 is merged, then rebases and tests in the main folder.
  - 03:20 A phase 1 done: commit `33f03b1` on `feat-a` (not run yet). B and C builders started phase 1 (code only) in their own worktrees, both from `33f03b1` (branches `feat-b`, `feat-c`). Merge order stays D1 → A → B → C → D2; each later branch rebases onto `mvp` and runs its tests in the main folder, one at a time.
  - 03:40 B phase 1 done: commit `3af2972` on `feat-b` (on top of A). To tell B in phase 2: seed the `nucipal-kb` volume by copying MISSING files on every start (never overwrite), so C's new KB files arrive without wiping approved runbooks.
  - 03:50 C phase 1 done: commit `d9f2d1d` on `feat-c` (on top of A). Alert metrics: `orders_sync_stale_price_ratio`, `orders_sync_request_error_ratio`, `orders_sync_queue_backlog`, `payment_webhook_failure_ratio`. D2 builder started phase 1 in a worktree from `d9f2d1d` (branch `feat-d2`). D1 is still running (since 02:56).

### Earlier (Saturday)

- Time of last update: Sat 28 Nov, 21:30. (Earlier notes in the loop files gave times up to 20 minutes ahead of the clock. Wave 1 really ran from about 21:17 to 21:26.)
- Rung 1 is green (21:51): `make e2e-demo` passed 3 of 3 runs. Times are in `LOG.md`. Verified on the running system: `LOKI_URL=http://lgtm:3100`, `PROM_URL=http://lgtm:9090`, `GRAFANA_URL=http://lgtm:3000`; log label `service_name`; metric labels `job` and `service_name`; old log lines are in Loki; the alert rule loads from the file. The image `grafana/otel-lgtm` is not pinned (today: v0.41.2). Pin it by digest before the move to the VM.
- The three other images build. The agent image passes the replay smoke test. Claude Code in the image: 2.1.332.
- Rung 2 is green (22:04): the real agent alone passed 3 runs in a row (3 of 4 in total; run 1 failed on the schema files, fixed). `apiKeySource` is `"none"`. One `investigate` turn takes 12 to 20 s on `claude-sonnet-5-5`. The `verify` turn works (1 run by hand). Details in `LOG.md`.
- Known weak point, not fixed: inside the agent container, read-only shell commands (`cat`, `find`, `sed`) run without an allow rule, and the Claude token is in the container environment. Not a hard wall. Out of scope for the happy path; put it in the morning report.
- Rung 3 and rung 4 are green (22:33). Preflight without the click: checks 1, 2, 3, 5, 6, 8 pass. Rung 3: 3 of 3 runs. Rung 4 (real agent, injected click): 4 of 4 runs, all 12 checks. Total time from the fault to "Alert resolved": 67.7 s in the last run. Details in `LOG.md`.
- Open points: (1) check 2 has a small margin: 12 to 24 s against the 30 s limit, likely from the 10 s `group_interval`. (2) The agent sees earlier test runs in Loki and mentions them ("the import re-ran at ..."); this fades about 2 hours after the last test. (3) Not run yet: a person's click (rung 5).
- Rung 5 is green (22:28): one run with Milan's real click passed all 12 checks. Event log: `fix_approved` by "Milan Došlić", `click_source: slack`. Proof: `e2e/runs/20261128T212230Z-real-wait`.
- THE HAPPY PATH IS DONE on the laptop, by the spec's bar: rung 4 green 4 of 4, rung 5 once. Not done: the remote machine (no VM yet).
- Restyle done (22:45): the stand-in's incident message and the three bot messages follow `docs/slack-message-design.md`. Channels are now named `inc-<number>-staleprices`. After the restyle: 3 of 3 runs passed (1 replay, 2 real with all 12 checks).
- Open points: (1) check 2 is close to its limit: 24 s against 30 s in 2 of 3 runs. Grafana sends the webhook about 20 s after the alert start; the cause is not found (guess: alert grouping inside Grafana, low confidence). (2) `standin/README.md` shows the old channel name format. (3) After back-to-back test runs the agent mentions the earlier runs; wait about 2 hours or restart `lgtm` with a clean volume before a demo.
- THE LOOP HAS STOPPED (stop rule: nothing is left that works without a person). The heartbeat cron job is deleted. Morning report: `loop/REPORT.md`.
- 23:00: `#incidents` channel added: one styled entry per incident with a link to its channel, updated to Resolved with a thread reply. 2 of 2 runs passed after it (1 replay, 1 real). Only test step 0 archives channels; `make incident` never does.
- Milan, 23:00: tonight everything stays on this laptop (no VM). The public link will be a screen-recorded video, not a showcase page. Risk told to Milan: the rules say the jury must click through alone.
- 23:05, Milan: no `make demo-clean` (dropped). Three features are decided but NOT to be built until Milan says go: A. ask the bot questions, B. runbook at the end approved by a person, C. many random fake incidents. Written down in `docs/next-features.md`.
- 23:15: the `#incidents` entry now fills in at resolve time: root cause, component, who approved, time to resolve. 2 of 2 runs passed (1 replay, 1 real). The system is up, clean, and only `#incidents` is open.
- NOTHING RUNS NOW. Wait for Milan: go for A, B, C or D in `docs/next-features.md`. D (added 23:20, changed 23:25): ready to deploy on a VM; judges join the Slack test workspace and start a fake incident there with a button. No web app (Milan's decision).
- Milan plans to run the night in a NEW session: Opus with `--dangerously-skip-permissions`, started with `/loop 15m`. That session has no memory of this one. It works from this file, `docs/build-spec.md` and `build-loop.md`. The permission commands of Part 1, step D are then not needed.
- Earlier note: at 21:51 all six secret keys in `.env` were empty. On each heartbeat: check which keys are filled (names only, never print values). Slack tokens filled: run `make preflight`, then rung 3 (`make e2e AGENT=replay CLICK=inject`). Claude token filled: run rung 2 (`make e2e-agent`). Both: rung 4.
- Wave 1 is done: four workers wrote the first code, one folder each. No worker ran Docker or installed packages.
- Wave 2 is done (21:29 to 21:35): one integration worker read all folders against the spec and fixed the mismatches. It ran nothing. Its report: endpoints, ports, headers, block ids, action ids, the `docker run` line, the agent result line, label names and URLs match. It fixed the three agent events in `connector/app/flow.py`, empty-value defaults in `connector/app/agent.py`, the `environment:` blocks in three compose files, and one line in `agent/prompt-investigate.md` (excerpts without the helper's prefix). All Python pins exist on PyPI. `docker:27.3.1-cli` exists. `grafana/otel-lgtm` and the Claude Code CLI are not pinned.
- Known risks for the first run, most likely first: (1) the preflight check 6 and the test expect `apiKeySource` to be exactly `"none"`; the real value for a subscription token is not known. Look at the raw value at the first real run and align the test (log it in `CHANGES.md`). (2) The Claude flags (`--tools`, `dontAsk`) and `--json-schema` with `$ref`, `anyOf`, `const` are not checked. (3) The `lgtm` image needs internet at start. (4) The replay fixtures do not match the real demo log lines; this matters only for looks.
- The root `docker-compose.yml` parses (`docker compose config -q`). The `Makefile` is written, not run.
- 21:45: Milan said `go` (downloads, local commits with no push, bot actions in the test workspace, SSH to the VM, heartbeat, caffeinate). Docker Desktop runs (12 CPUs, 31 GB). Branch `mvp`, first commit `fd72e30` (scaffold, nothing run). The heartbeat cron job runs at minutes 4, 19, 34, 49. `caffeinate` runs for 12 hours.
- Wave 3 is running since 21:47, two workers: (a) rung 1, `make e2e-demo` until 3 passes in a row, owns `demo/` and bug fixes in `e2e/`; (b) image builds for `standin/`, `connector/`, `agent/` and the replay smoke test of the agent image.
- Tokens: Milan made the Slack workspace. A browser agent makes the two Slack apps and prints the four `.env` lines; Milan pastes them here. The Claude token comes from `claude setup-token` by hand. The permission commands (Part 1, step D) are not run yet.

| Worker | Folders | Status |
|---|---|---|
| Demo system | `demo/` | code written, not run. Guesses to test at the first run: (1) alert files mount at `/otel-lgtm/grafana/conf/provisioning/alerting/` (worker: about 85% sure). (2) `LOKI_URL=http://lgtm:3100`, `PROM_URL=http://lgtm:9090` (about 85%). (3) metric label `job="orders-sync"` (about 75%). (4) `execErrState: OK` and `noDataState: OK` are accepted (about 70%). (5) Loki takes 2 hours of old log lines: not checked. The `lgtm` image downloads a Grafana plugin at start, so it needs internet. |
| Connector and stand-in | `connector/`, `standin/` | code written, not run. Open points: (1) it uses `http://lgtm:3100` and `:9090` when `LOKI_URL` and `PROM_URL` are empty: check against `demo/README.md`. (2) It gives channels named `inc-preflight-...` a one-button message and logs `preflight_clicked`: align with `e2e/preflight.py`, and keep only one Socket Mode process. (3) Package versions are pinned from memory: check at the first build. |
| Agent and knowledge base | `agent/`, `kb/` | code written, not run. Read in the docs today: the answer of `--json-schema` is in `structured_output` on the last `result` line; the `init` line has `apiKeySource`. Guesses to test at the first run: (1) which `apiKeySource` value a subscription token shows. (2) `--json-schema` accepts `$defs`, `$ref`, `const`, `anyOf`. (3) The image installs Claude Code with the official install script, version not pinned. |
| Test and preflight | `e2e/` | code written, not run. Its own choices: check 6 reads the agent result from the event log (spec 4.3.1 now says where); check 7 needs excerpts of 8 or more characters; check 10 also reads `click_source`; check 12 also checks the order of the 10 events; preflight check 3 fails while the connector runs. API guesses to test: the Grafana rules call for an anonymous Viewer, `apiKeySource: "none"`, the `sk-ant-` token prefix. |

## Next steps

DONE. Design job, after rung 4 is green (not before; it must not break the checks): restyle the stand-in's incident message and the bot messages after `docs/slack-message-design.md` (layout of a real incident.io entry that Milan gave at 22:16; every incident has its own channel). Keep the block ids.


1. Done: the four worker reports are collected. The root compose file and the `Makefile` exist.
2. Done: the integration worker's report is collected. Its one edit inside `e2e/` is in `CHANGES.md`.
3. Wait for `go` before any download, any Docker run, and any commit.
4. After `go` and Docker: rung 1 (`make e2e-demo`).
5. After the Slack tokens: `make preflight`, then rung 3.
6. After the Claude token: rung 2, then rung 4.

## Waiting on a person

See `NEEDS_HUMAN.md`.

## Attempts and stuck points

None yet.
