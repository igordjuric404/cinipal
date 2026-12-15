# Night build report, Sunday 29 Nov, 10:50

## What changed

- All four features from `docs/next-features.md` are built, tested and merged into `mvp`. The branch is local only and is not pushed. The last commit is `b456917`.
  - A: ask the bot in an incident channel.
  - B: a runbook draft after recovery, saved only after a person approves or edits it.
  - C: 7 random fake incident kinds, each with its own alert, cause and fix.
  - D: one-command deploy to a VM, and a "Start a fake incident" button for the judges.
- A hardening pass after the features. It covers token safety, safe runbook saves, escaped Slack text, and edge cases of the judge button.
- Every test was written first, shown red, then locked (`e2e/LOCK.sha256`, 44 files). No builder changed a locked file. The lock check passes now.

## What it means

- With a VM, `make deploy HOST=<alias>` sets up the whole system in a few minutes. On a fresh simulated Ubuntu VM it took 189 s.
- A judge can press the button in `#incidents`. The bot then investigates a random incident for real and proposes the fix. After Approve, the alert clears and the button comes back.
- The laptop is in demo state now: 4 services healthy, test hook off, no fault, one pinned start button.

## Decisions for Milan

1. **Get a VM** (Ubuntu 24.04, 4 vCPU, 8 GB, not a Tenderly account). Then follow `docs/deploy.md`: `make deploy HOST=cinipal-vm`, then `make e2e-remote HOST=cinipal-vm`. I recommend running the demo from the VM.
2. **Laptop as the fallback.** Docker's disk is on the external T7 drive. At about 09:29 Docker stopped, and the laptop slept from 09:31 to 10:29. A Docker restart at 10:30 failed because the drive was not back yet. If you demo from the laptop, keep the drive connected and keep the laptop awake.
3. **Judges' access.** Invite the judges to the Slack test workspace. Ask the organizers whether Slack plus a video meets the public-link rule. Slack needs a login.
4. **One open test dispute** (`loop/TEST_DISPUTES.md`). If two ask tests run less than 5 minutes apart, the second can fail with a correct answer. My recommendation: keep the test as it is. It does not affect the product.
5. **The Claude token stays in the agent container's environment.** The guards are 28 deny rules (env, `/proc`, encoders, network tools) and redaction of every Slack post. A stronger option (Claude Code's Bash env scrub) needs bubblewrap, and Claude did not start with it. My recommendation: accept this for the demo.

## Morning checks that need a person (about 10 minutes)

The night injected Slack events and clicks. These real clicks were never done:

1. One real Approve click in an `inc-` channel.
2. One real Edit click on a runbook draft. Does the form open? The night could not test this, because Slack needs a real click for it.
3. One real press of "Start a fake incident".
4. One real `@Cinipal` question in an `inc-` channel.

Old test runs stay in Loki, and the agent may mention them. The last test run ended at about 10:45. For a laptop demo, start after about 12:45. A fresh VM has no old runs.

## Results

Folder names are UTC times. All folders are in `e2e/runs/`.

| Feature | Test | Result | Evidence |
|---|---|---|---|
| A, ask | `make e2e-ask`, real agent | 2 runs in a row green; green again after B, C and hardening | `031523Z`, `032416Z`, `035026Z`, `052045Z`, `063748Z` (`-ask-real`) |
| A | replay must fail | red on checks 1 and 2, as required | `032826Z-ask-replay` |
| B, runbook | `make e2e-runbook`, real | 2 runs in a row green; green again after C and hardening | `033712Z`, `034209Z`, `051436Z`, `064123Z` (`-runbook-real`) |
| B | discard, and replay must fail | discard green; replay red on the session-file checks | `034710Z-runbook-discard-replay`, `035339Z-runbook-replay` |
| C, 7 kinds | `make e2e-scenarios`, real | 189 pass, 0 fail; each kind right in 2 of 2 (on `c4300d7`) | `043046Z-scenarios-all` |
| C | after hardening | 3 kinds, then 2 kinds, each right in 2 of 2 | `073031Z-scenarios-agent`, `093716Z-scenarios-agent` |
| C | live check with the demo's own random values | 5 of 5 kinds right: component, action and value | `081142Z-live-check` |
| C | replay must fail | red on checks 2 to 5 | `052507Z-scenarios-all` |
| D, deploy | `make e2e-deploy` on simulated VMs, all features in | pass: fresh 189 s, update 20 s, reboot back to healthy 25 s, bundle path 233 s | `075411Z-deploy` |
| D, judge button | `make e2e-judges` (guards) | 2 runs in a row green, twice (before and after hardening) | `054334Z`, `055515Z`, `064851Z`, `070115Z` (`-judges-guards`) |
| D | real agent, leak check | no kind or value reached the agent | `060633Z-judges-leak`, `082119Z-judges-leak` |
| D | judge path, live | press → right fix → Approve → resolved at 72 s → button back at 75 s | `081142Z-live-check` |
| All | `make e2e-strict` (the 12 checks plus session and Docker checks) | green after every merge; last run on `b456917` | `075245Z-strict-real-inject` |

Times from the live check: root cause 33–71 s after the fault, resolved 54–98 s after it.

## Weak points and counter-evidence

- **Small samples.** Each kind passed in 2 of 2 attempts, and the live check made 1 attempt per kind. We know little about how often the agent is wrong.
- **One full regression step did not finish.** The Docker stop interrupted the full `make e2e-scenarios` on `b456917`. I did not run it again. All 7 kinds passed it on `c4300d7`. After the hardening, 5 kinds passed the live check and 5 kinds passed short runs. More runs before the demo would also add old incidents to Loki.
- **Not tested on a real cloud VM.** The simulated VM is arm64 in Docker Desktop. A real VM is usually amd64 and uses systemd. All pinned images include amd64.
- **The judge button's early-end paths** (a failed agent, an archived channel) were tested with fakes only, not live.
- **Grafana's admin password** must stay `admin`. The lgtm health check uses it.
- **Approve rights.** Anyone in the workspace who is not a bot may click Approve.

## What is faked

- The incident tool is our own stand-in Slack app, not incident.io.
- The knowledge base is hand-written Markdown about a fictional company, Acme.
- The demo app, its logs, metrics and false leads are ours. The faults are simulated.
- The night tests injected clicks and Slack events through a test hook. The hook is off in demo state.

## How it ran

- Opus workers built each feature in their own git copy, then tested on the shared Docker stack, one at a time. A fresh reviewer checked each diff for shortcuts before the merge. No reviewer found a cheat.
- Step times in `loop/STATE.md` before 06:40 ran up to 30 minutes ahead of the clock. `loop/LOG.md` has the per-run lines.
- 5 worker git copies are left in `.claude/worktrees/`, each with an ignored `.env` link. Remove them with `git worktree remove <path>` when you no longer need them.

## How to run it

- `make up` starts everything. `make incident` starts a random fake incident (`SCENARIO=<kind>` for one kind). `make reset` cleans up.
- On a VM: `docs/deploy.md`.
- The earlier report (Saturday, happy path) is in git history: `git show a7a3b50:loop/REPORT.md`.
