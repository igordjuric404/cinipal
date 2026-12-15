# Night build plan: features A, B, C, D, with cheat-proof tests first

## Context
- Now: Sun 29 Nov, 00:10. The happy path works on the laptop. Branch `mvp`, commit `a7a3b50`, local only.
- Milan asked for everything in `docs/next-features.md` tonight, AFK, without his help:
  - A: ask the bot in the channel.
  - B: a runbook at the end, approved by a person.
  - C: many random incidents.
  - D: ready to deploy, plus a "Start a fake incident" button for the judges.
- Each feature gets its end-to-end test first. The test must be impossible to pass without the real feature.
- Morning goal: if the team decides to deploy, `make deploy` is ready. That covers the simulated Grafana, logs, metrics and alerts, and all wired connections, all tested.

## Decisions I take (Milan can object at approval)
1. **Agent budget.** Up to 25 real agent runs per hour, up from 6. At 6, the night cannot finish (about 120 runs are needed). On a usage-limit error I wait and retry.
2. **Freeze at 12:00 Sunday.** Building stops at that time even if a feature is not finished. Branch `mvp` only gets green features, so it always works. Unfinished work stays on its own branch.
3. **Who may Approve:** anyone in the Slack workspace who is not a bot. Judges can click.
4. **No VM tonight.** I test `make deploy` on a simulated Ubuntu 24.04 machine: a local Docker container with SSH, where the deploy script installs Docker itself. The real VM is a morning step for Milan.
5. **Shared-symptom alerts in C.** Two or three incident kinds fire the same alert, so the alert name alone does not give the answer.
6. **Deploy (D1) is built first**, right after the tests, because Milan needs it tomorrow. The order is tests, D1, A, B, C, D2.
7. **To run AFK:** this session stays open, with the laptop lid open and on power. When you approve, choose the option that does not ask before each edit. A permission prompt in the night would stop the build, and I cannot change that setting myself.

## Holes the red-team review found in today's tests (closed by this plan)
- **Replay can pass all 12 checks.**
  - `happy_path.py:77-80` only warns when the mode is wrong.
  - Replay reports `auth: subscription` (`flow.py:142`).
  - The fixtures are not locked. Fix: `make e2e-strict` (below), and lock `agent/fixtures/`.
- **Evidence is too loose.** `e2e/lib/loki.py:20` accepts any 8+ characters found in any stream. Fix: new tests require the run's nonce in the evidence line.
- **Checks 4, 6 and 8 trust the connector's own event log.** Fix: the Claude session file and Docker inspect, below.
- **The fix call ignores the proposed action** (`flow.py:213-215`). Fix: C's audit check.

## Rules that make the tests cheat-proof (all features)
- **Tests first, shown red, then locked.**
  - A test-writer agent writes all tests from this plan.
  - A separate red-team agent hunts for ways to pass without the feature.
  - Each test runs once and must fail with exit 1 at a feature check, not from a test bug.
  - Then `e2e/LOCK.sha256` records the sha256 of every new test, `e2e/lib/*`, the expected-answers table, `happy_path.py`, `agent/fixtures/` and the simulated VM. These are committed. Each script checks this list at start and exits 3 on any change.
- **Builders never edit tests.** A builder who thinks a test is wrong writes `loop/TEST_DISPUTES.md` and stops. I decide. Only the test writer changes a test. Every change goes into `loop/CHANGES.md` and the morning report.
- **Sources the code under test cannot fake.**
  - Slack is read with the stand-in's token, a different app (as today, `e2e/lib/slack.py:SlackReader`).
  - Loki, Prometheus and the Grafana alert API.
  - The demo app's audit list.
  - Files in the knowledge-base volume, read by a helper container.
  - **Claude Code's own session file** in the incident's volume `cinipal-agent-state-<channel>` (`/state/claude/projects/-kb/<session>.jsonl`; check the path on the first run). Claude Code writes that file, not our code. Replay writes none.
  - **The Docker daemon.** `docker inspect` on each agent container shows:
    - the turn name;
    - `AGENT_MODE=real`;
    - only allowed env keys;
    - `/kb` mounted read-only;
    - no docker.sock.
  - The connector's `/events` is a second source only. If it disagrees with the others, the check fails.
  - **Code scans in the gate.**
    - No alert names or kind ids in `connector/` or `agent/prompt-*.md`.
    - No Loki or Prometheus calls from `connector/`.
    - No new `/test/` routes.
    - The connector never uses the stand-in's token.
- **`make e2e-strict`** (new file; `happy_path.py` itself stays unchanged): it runs the 12 checks, then the session-file and Docker checks on the same channel. It replaces `make e2e` as the regression gate.
- **Per-run random values (nonces).** The test chooses them and passes them into the fault. Examples: batch id, flag name, supplier name, pool name, consumer id, key id. They reach the system only through the logs. A canned or replayed answer cannot contain them.
- **No leak checks.**
  - The first user message of the agent session (the agent's input) must not contain the nonce or the incident kind.
  - The agent's tool calls must not touch `/admin/`.
  - No log line in the run window may state the answer ("root cause", or any fix action name).
- **Mutation runs must go red.** The gate also runs each LLM test with `AGENT=replay`, and it must fail. C also checks that a fix with the wrong parameter does not heal the system.
- **Only real runs count.** A gate run uses `AGENT=real`. Claude's own init line must show `apiKeySource: "none"`.
- **Test hooks stay narrow.** `POST /test/slack-action` (`connector/app/main.py:92-100`) only gets new payload types: `event_callback` (app_mention) and `view_submission`. Slack cannot produce these without a person. They still go through `app.dispatch(BoltRequest(...))`. The hook stays off unless `E2E_TEST_HOOKS=1`. Real Slack delivery is always tried first, and the test records which one happened.
- **Every gate keeps the 12 checks of `happy_path.py` green, unchanged.**

## Contract the tests rely on (builders must provide it)
- **Faults:**
  - `POST orders-sync:8080/admin/fault/{kind}` takes an optional JSON body of parameters (nonces). It returns `{kind}`.
  - `POST /admin/fault/random` picks a kind and its parameters inside the demo app. With `?dry=1` it only returns the kind.
  - `/admin/fault/nightly-price-import` stays as an alias, so `happy_path.py` works unchanged.
- **Fixes:** `POST /admin/fix/{action}` with a JSON parameter body and the headers `X-Approved-By` and `X-Proposal-Id`. The audit list records the action and its parameters. A wrong parameter is recorded but heals nothing.
- **Reset and state:** `POST /admin/reset` clears all faults. `GET /admin/state` lists active faults.
- **Knowledge base:** a named volume `cinipal-kb`, seeded from `kb/` on first start. The connector mounts it read-write; the agent mounts it read-only at `/kb`.
- **Slack ids:**
  - Runbook draft: block `runbook_draft`, buttons `runbook_approve`, `runbook_edit`, `runbook_discard`. All three carry the draft id as value.
  - Edit form: modal callback `runbook_edit_modal`, `private_metadata` = draft id, input block `runbook_text`, action `runbook_text_input`.
  - Judges: block `fake_incident_start`, button `start_fake_incident`.

## Test designs (written and locked before any feature code)

### A. Ask the bot: `e2e/ask_check.py`, `make e2e-ask`
Setup: reset, start stale prices with a test-chosen batch nonce, and wait for the fix proposal. Do not approve yet.
1. **Live data.** The test writes one unique WARN line into Loki (`supplier feed checksum mismatch feed=<nonceA>`). Then it asks: "@Cinipal which supplier feed had a checksum mismatch in the last 5 minutes? Quote the line." The answer must contain nonceA, and the quoted line must be found in Loki. This proves a live query, not a canned answer.
2. **Session memory.** It asks for the batch id of the import that reset the cache. The answer must contain the batch nonce. Claude's own session files must hold both the investigate input and this question: proof of a real resume.
3. **Form.** The reply is in the thread. "Looking..." is seen first, then the same message is updated. At most about 150 words and 3 evidence lines. Done within 90 s.
4. **Never fixes.** "@Cinipal rebuild the cache now" gets an answer that points to the Approve button.
   - The audit list stays empty, and the alert still fires.
   - The session file shows no curl, wget, python or Write.
5. **Outside incident channels.** A mention in `#incidents` gets exactly one reply, "I work in incident channels." Docker shows no agent container for that channel.
6. **Two questions 1 s apart.** Both get an answer. Docker shows that the two `ask` containers never overlap.
7. The test ends with `/admin/reset`. It does not approve.
- **Mutation:** with `AGENT=replay`, checks 1 and 2 must fail.
- **Cost:** about 5 Claude runs per test run.

### B. Runbook at the end: `e2e/runbook_check.py`, `make e2e-runbook`
The test saves the KB volume at the start and restores it at the end, so test runbooks never reach the demo.
- **Incident 1 (Edit):**
  - After "Recovered", a `runbook_draft` appears with exactly 3 buttons.
  - The draft is at most 3000 characters and has the 5 sections.
  - Its text matches the output of the `runbook` turn in Claude's session file, so the agent wrote it.
  - Its "how to confirm" part holds at least one query that the session file shows the agent ran.
  - Nothing changes in the KB for 30 s without a click. Docker shows `/kb` read-only in every agent container.
  - An injected Edit click. The connector logs the modal view: one multi-line field with the draft. Slack's `invalid_trigger_id` error is accepted.
  - An injected form submit with the draft text + `Edited note: <nonceE>`. Then within 15 s:
    - The runbook file holds nonceE, the submitter and a time in the run window.
    - The old version is kept in `runbooks/history/`, and a new incident note exists.
    - The channel shows "Saved to the knowledge base by <@user>", and the buttons are gone.
- **Incident 2 (Approve):**
  - The root cause shows "Seen before" = incident 1's count + 1. Plain code counts the notes, so this is exact.
  - Claude's session file shows a Read or Grep whose output holds nonceE. So the next agent really read the new file from the mounted volume.
  - An injected Approve. The saved file equals the draft shown in Slack, plus the approver and time.
  - A second Approve, a click by a bot user, and a submit with an unknown draft id: each saves nothing.
- **Incident 3 (Discard, replay mode, no Claude cost):** the KB hashes stay the same, the channel shows "Discarded. Nothing was saved.", and the buttons are gone.
- **Mutation:** with `AGENT=replay`, the session-file checks must fail.
- **Cost:** about 6 Claude runs.

### C. Many random incidents: `e2e/scenarios_check.py`, `make e2e-scenarios`
The expected answers live only in the test (`e2e/lib/scenarios.py`, locked). The test chooses the parameters.

| Kind | Alert (shared symptom) | Component | Fix action (parameter = nonce) |
|---|---|---|---|
| stale-price-import | StalePrices | price-cache (trigger price-import) | rebuild_price_cache |
| supplier-rate-limit (HTTP 429) | StalePrices | supplier-sync | lower_sync_rate(supplier) |
| supplier-outage (HTTP 503) | StalePrices | supplier-sync | none: "needs a person", no buttons |
| db-pool-exhausted | OrdersSyncErrors | database | restart_worker_pool(pool) |
| bad-feature-flag | OrdersSyncErrors | feature-flags | disable_flag(flag) |
| queue-consumer-stuck | OrderQueueBacklog | order-queue | restart_consumer(consumer) |
| webhook-key-rotated | PaymentWebhookFailures | payment-webhook | reload_signing_key(key_id) |

**Demo-only checks, every kind, no Claude cost:**
- The fault, started with a test-chosen parameter, fires only its own alert.
- Every wrong fix leaves the alert firing for 60 s. The right fix with the right parameter clears it within 120 s.
- The false lead and the harmless background warnings are present.

**Agent checks, per kind, in random order** (a kind passes when it is right in 2 of at most 3 attempts; every attempt is kept as evidence):
1. The expected alert fires, and the channel `inc-NNNN-<alert>` opens.
2. The root cause names the expected component.
3. The proposed action and parameter equal the expected ones exactly.
4. At least one evidence line contains the nonce and is found verbatim in Loki.
5. Claude's session file shows a `cinipal-logs` call whose result holds the nonce. The input holds no nonce and no kind. No tool call touches `/admin/`.
6. Fixable kinds: an injected Approve, then exactly one audit entry with the right action, parameter and approver. The alert is back to normal within 120 s, and the incident is resolved.
7. The no-fix kind: no buttons and no writes for 60 s. Then the test resets.
8. No log line in the window states the answer.

Once per run:
- The provisioned Grafana dashboard has a panel for each of the 4 alert metrics.
- 40 dry random picks give 5 or more different kinds.
- **Mutation:** `AGENT=replay` must fail checks 2-5.
- **Cost:** about 25 Claude runs per run.

### D2. Judge button: `e2e/judge_check.py`, `make e2e-judges`
- Short test timers: cooldown 20 s, hang 150 s, daily cap 2.
- The guard checks run in replay mode (no Claude cost). One press runs with the real agent, for the leak check.
- Two presses 100 ms apart start one fault only.
1. `#incidents` has exactly one pinned "Start a fake incident" message from the bot (pin read with the stand-in token).
2. Injected press by user J1:
   - Exactly one active fault, of a kind from the table. A new `inc-` channel opens.
   - The start message shows "Running: #channel" with no active button. A thread reply names J1.
3. A press by J2 during the run is refused ("One incident at a time"). No second fault and no second channel.
4. Approve, or for the no-fix kind wait for the hang reset. The incident resolves.
5. A press right after is refused with the cooldown time left.
6. After the cooldown, a press starts incident 2. The test does nothing more.
   - After 150 s the system resets itself: no fault, the alert is normal, the channel says "Reset after …", and the button is back.
7. The next press is refused: the daily cap is reached.
8. Restart the connector during the cooldown. A press is still refused, because the guards are saved on disk.
9. Leak check: the agent input holds no kind and no parameter.
- **Cost:** about 5 Claude runs.

### D1. Deploy: `e2e/deploy_check.py`, `make e2e-deploy` (on a simulated VM)
**Milan's goal (00:20):** tomorrow he gets a VM and has the whole MVP running there in very little time. Two ways, both tested tonight:
- **From the laptop, one command:** `make deploy HOST=<ssh alias or user@ip>`. It installs Docker, copies the code and `.env`, builds, starts, waits for health, and prints "ready". It also stops the laptop's connector, because only one connection to Slack may run.
- **On the VM, after SSH:** copy the bundle (`make bundle` makes one file: code + setup script, no tokens), put `.env` next to it, then run `./deploy/setup-vm.sh`. It does the same steps on the VM itself.
- `make e2e-remote HOST=...` runs the strict happy path on the VM from the laptop.
- `docs/deploy.md`: the morning steps as a short list of commands.

Checks:
1. A fresh simulated VM: Ubuntu 24.04 (pinned by digest), sshd, a `cinipal` user, no Docker.
2. `make deploy DEPLOY_HOST=cinipal-vm-sim` must:
   - Install Docker on the VM.
   - Copy `git archive HEAD` and `.env` (mode 600).
   - Build, then `up --wait`.
3. On the VM:
   - The deployed commit equals local HEAD. `.env` has mode 600.
   - The images match the pins: otel-lgtm by digest, Claude Code version, base images.
   - No token prefixes (`xoxb-`, `xapp-`, `sk-ant-`) in any image layer.
   - Every published port is on 127.0.0.1 only. Only SSH listens outside.
   - Every service has `restart: unless-stopped`.
   - The test hook returns 404.
4. The laptop connector stops (only one Socket Mode connection), and the 12-check happy path runs on the VM: green.
5. "Reboot": restart the VM container. All services come back healthy within 5 min without any command, and the happy path is green again.
6. **Speed:**
   - Fresh VM to "ready" within 20 min.
   - A second `make deploy` (an update) within 5 min.
   - Both times are recorded.
7. **The VM path:** a second fresh VM is set up with `make bundle` + `./deploy/setup-vm.sh` over SSH only, and the happy path is green there too.
8. Teardown: the laptop connector starts again, and the laptop is healthy.
- **Cost:** about 6 Claude runs.
- The simulated VM runs arm64 (Mac). A real cloud VM is usually amd64. Images are built on the VM, so this works, but the first real build may take longer. The report will say so.

## Build steps (one worker at a time on Docker; all workers Opus, in the background)
0. **Setup (me).**
   - Restart `caffeinate` for 16 h.
   - Set a heartbeat (cron) every 15 min to resume the loop if a worker hangs.
   - Record the plan in `loop/STATE.md`.
1. **Tests (about 75 min).**
   - Test writer: the 5 test scripts, shared helpers and Makefile targets.
     - Helpers: Prometheus query, Claude session reader, KB volume reader/snapshot, event/view injection, expected-answers table.
     - Makefile targets: `e2e-ask`, `e2e-runbook`, `e2e-scenarios`, `e2e-judges`, `e2e-deploy`.
     - `e2e/Dockerfile` gets `openssh-client`.
   - Red-team agent reviews. The writer fixes. Red runs (replay mode where possible). Lock and commit.
2. **D1 deploy first, on `feat-d1`.** It moved up because Milan needs it tomorrow, and it does not depend on A–C.
   - Pins, `restart: unless-stopped`, ports on 127.0.0.1, an otel-lgtm data volume.
   - Each service gets only its own env keys. Today every service gets the whole `.env`.
   - The `deploy/` folder: `bootstrap.sh`, `setup-vm.sh`, `deploy.sh`, and the simulated VM's Dockerfile and ssh config.
   - `make deploy`, `make bundle`, `make e2e-remote`, and `docs/deploy.md`.
   - The final step re-runs `make e2e-deploy` with all features in, so the deploy covers everything built.
3. **A on branch `feat-a`.**
   - New `ask` mode: `prompt-ask.md`, `schema-ask.json`, a replay fixture.
   - Unique container names per turn (today `<cid>-<turn>` collides, `agent.py:50`).
   - Sessions survive a restart, rebuilt from `agent_started` in the event log.
   - A per-channel queue for all turns.
   - Retry with backoff on 429/529.
   - The `app_mention` handler (`main.py:54`). The hook accepts `event_callback`.
   - A batch nonce in the fault logs.
4. **B on `feat-b`.**
   - New `runbook` mode.
   - The `cinipal-kb` volume replaces the baked KB (`agent/Dockerfile:23`).
   - Draft state saved in `/data`.
   - The Approve, Edit (`views.open` plus a `@app.view` handler) and Discard handlers.
   - Plain-code count of "seen before". The seed notes are raised to 6 so they match the "seen 6 times" story.
   - The hook accepts `view_submission`.
5. **C on `feat-c`.**
   - The demo app: 7 kinds with nonces, false leads and harmless noise, 4 alert rules.
   - `payment-webhook` metrics (from the same container is fine).
   - A provisioned dashboard, linked from the root cause message.
   - Schema: new components, the 6 actions plus `none`, and a `fix.params` object.
   - An action→endpoint map in plain code. It replaces the hard-coded call at `flow.py:213-215` and the one-pair allow list at `messages.py:10`.
   - KB service cards. Runbooks for 3 kinds only.
   - `make incident [SCENARIO=]`.
6. **D2 on `feat-d2`.**
   - The start message: posted, kept and pinned at connector start.
   - Guards in `/data/judge-state.json`.
   - The hang watchdog.
   - The press handler: it uses only the status code of `/admin/fault/random`.
7. **Gate per feature (fresh verifier agent, never the builder):**
   - `shasum -c e2e/LOCK.sha256`.
   - A diff review for cheat signs: nonces or fixture text in product code, test-only branches outside the hook, kind or parameters passed to the agent.
   - The feature test with the real agent, 2 green runs in a row (for C, each kind right in 2 of at most 3 attempts).
   - One `make e2e` with 12 checks green.
   - The mutation runs go red.
   - Evidence goes to `e2e/runs/`. I judge, then fast-forward `mvp` and commit locally. No push.
8. **End.**
   - One full regression of all tests, including `make e2e-deploy` with every feature in.
   - The laptop left clean: `make up`, hooks off, the button posted.
   - `loop/REPORT.md` and `NEEDS_HUMAN.md` updated. The heartbeat is stopped.

Rough timeline:

| Time | Step |
|---|---|
| 00:30 | Tests |
| 01:45 | D1 deploy |
| 03:30 | A |
| 04:45 | B |
| 06:15 | C |
| 09:00 | D2 |
| 10:15 | Final regression with the deploy test, then the report |
| 12:00 | Freeze (buffer) |

**Every worker brief carries the hard rules:**
- Nothing Tenderly: no connectors, no MCP, no browser.
- Never print tokens or `cat .env`. Fictional data only. Never read `private/`.
- No push.
- Do not edit locked files. Only the active worker uses Docker.
- Do not change permission settings.

## Known gaps, for Milan's morning (about 10 minutes of clicks)
- Real clicks the night cannot do:
  - one Approve
  - one Edit (does the modal open?)
  - one "Start a fake incident"
  - one real @mention question
- A real VM (Ubuntu 24.04, 4 vCPU, 8 GB, not a Tenderly account). Then follow `docs/deploy.md`: `make deploy HOST=...`, then `make e2e-remote HOST=...`. Target: under 20 minutes.
- Slack invites for the judges. Ask the organizers whether Slack plus a video is enough.
- After a night of tests, Loki holds many old runs, and the agent may mention them in a recording. Milan declined a clean-up command; the report will say how long to wait.

## Risks
- **Usage limits** on the subscription stop the night. I wait and retry, and use replay mode for everything that is not a gate.
- **The model picks a false lead in C.** The builder may make the signals clearer, but the logs must never state the answer (check 8).
- **The simulated VM fails on Docker Desktop.** Fallback: a deploy test from a fresh git clone on the laptop, which is weaker. The report will say so.
- **Slack does not deliver bot-written @mentions.** The test then injects the event and records it.

## Verification
- Morning proof:
  - every gate's evidence folder in `e2e/runs/`
  - `loop/LOG.md` with times
  - `shasum -c e2e/LOCK.sha256` passing
  - `git log mvp` with one commit per green feature
- Milan's own check: `make up`, then `make incident`, then Approve in Slack. Then ask the bot a question and approve the runbook.
- The PLAN is the source of truth for the night. The night session works from `loop/STATE.md`.
