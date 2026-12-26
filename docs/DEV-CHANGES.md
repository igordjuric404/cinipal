# Development setup changes

One log of every change to the development setup: docs, tests, tooling, CI.
App behaviour (`connector/app/`, `standin/app.py`, `demo/app/`, `agent/bin/`, prompts, schemas)
is not changed by anything listed here. Newest batch first.

Numbers refer to the audit list of 4 Dec 2026 (sections A, C, D, E, F, G, H).
Section B (git and branches) and item 20 (nightly CI) were left out on request.

---

## 2026-12-26: legacy event log test flag (M06-09)

- The connector's legacy `GET /events` needs an admin personal API key outside test mode.
  `E2E_TEST_HOOKS=1` or `CINIPAL_LEGACY_EVENTS_OPEN=1` keeps the unauthenticated read used by
  the locked e2e scripts. The Makefile exports the compatibility flag only for `e2e*` targets;
  `make up` and `make demo-ready` leave the endpoint admin-only.

---

## 2026-12-25: setup-checklist demo override

- `SETUP_CHECKLIST_DEFAULT_STATE=closed` closes the new org setup checklist at connector start.
  The connector compose file uses that value because the demo stack is already wired together;
  this keeps `make up`, `make demo-ready` and the locked e2e investigations working. Set it to
  `open` to exercise the onboarding gate. `SETUP_REQUIRED_INTEGRATIONS` is a comma-separated
  integration list and defaults to `slack,orders-sync`.
- `scripts/setup_checklist_check.py` is the non-locked live check for the gate and for
  `GET /healthz?detail=connections`; run it like the other scripts in `CLAUDE.md`.

---

## 2026-12-25: make targets run the demo profile (M02-06)

- The `Makefile` exports `CINIPAL_DEMO_PROFILE=1` unless it is already set, and `deploy/setup-vm.sh` sets it, so
  the demo connections get write access (D22). A plain `docker compose up` leaves them read-only on a fresh
  database. New live check: `scripts/gate_check.py`.

---

## 2026-12-25: `make plan` can write the board again

- `docker compose run -v` no longer overrides the read-only `docs/plan` mount from `tests/compose.yml`, so
  `make plan` failed with "Read-only file system". New `tests/compose.plan.yml` re-mounts it writable through
  `PLAN_DIR`; the `plan` target uses it. `make test` still mounts every folder read-only.

---

## 2026-12-25: CI skips irrelevant changes

- `.github/workflows/ci.yml`: a push that changes only files no CI step reads (root `*.md`, the `agent/`, `demo/`
  and `standin/` READMEs, `docs/` except `docs/plan/`, `kb/`, `slack/`) no longer starts CI. A new CI step that
  reads one of these must remove it from `paths-ignore`.

---

## 2026-12-15: product research and implementation plan

### Done

- `docs/product/`: research on Resolve AI and Traversal, the deep spec per area (1 915 requirements) and gap
  maps against this repo. Start at `docs/product/README.md`.
- `docs/plan/`: the implementation plan (`PLAN.md`), the tracker and audit log (`TRACKER.md`), one ticket file
  per buildable unit under `tickets/`, open decisions (`DECISIONS.md`), and `requirements.csv` (every P0/P1 requirement and its epic).
- `scripts/plan.py` and `make plan`: rebuild the board in `TRACKER.md` and check the plan (every P0/P1
  requirement in exactly one ticket, valid statuses and dependencies).
- `tests/test_plan.py`: `make test` fails when the plan and the board disagree. `tests/compose.yml` mounts
  `docs/plan` read-only for it.

---

## 2026-12-04: branch `dev-setup`

### Done

| # | Change | Files | Why |
|---|---|---|---|
| A1 | Fixed wrong statements in `CLAUDE.md`. Removed: the pointer to a missing `../CLAUDE.md`, the `.claude/worktrees/` line (the folder is gone), "no unit tests, no lint", the night-process step for new kinds. Corrected: `e2e-scenarios-demo` does need Slack tokens (it starts the whole stack); the kind-id code scan was never automated (now it is, see C14/C15); the lock covers only 2 of 4 replay fixtures, and 4 test scripts never check it. Added the new targets. | `CLAUDE.md` | Agents follow this file word for word. |
| A2 | New root `README.md`: what the project is, a diagram, the folders, what the host needs, an 8-step setup from zero (both Slack apps from the manifests, the `connections:write` app-level token, `claude setup-token`, `.env`, preflight, up, first incident), everyday commands, the three test levels, CI. | `README.md` | There was no README and no ordered setup guide. |
| A3 | Folder READMEs: replaced the "not run" status lines; added the missing connector modules (`kb.py`, `runbook.py`, `judge.py`); fixed the stand-in channel name format. | `agent/README.md`, `connector/README.md`, `standin/README.md` | They said the code had never run. |
| A4 | `.env.example`: every setting the compose files pass, as commented defaults, plus where each token comes from. | `.env.example` | 11 settings were not listed. |
| A5 | New knowledge-base guide: folders, file names, the `runbook:` front matter, how "seen before" is counted. Put in `docs/`, not `kb/`: the connector copies every file of `kb/` into the agent's knowledge base. | `docs/knowledge-base.md` | The format was not documented anywhere. |
| A6 | Hackathon material moved to `docs/history/`: `loop/` (night-build log, state, report, test disputes), `docs/night-plan.md`, `docs/next-features.md`. The two still-useful live checks moved to `scripts/` (usage lines updated). | `docs/history/`, `scripts/end_state.py`, `scripts/live_check.py` | History, not current docs; agents kept citing it. |
| C13 | Unit tests: 66 tests, about 0.5 s. Covered: knowledge base (front matter, ids, "seen before" count, runbook save, stale-draft refusal, history copy), the fix allowlist and token redaction, judge-button rules, the agent `docker run` command (env allowlist, read-only KB), the demo fault and fix rules (every fix heals its fault, a wrong value does not). They run in Docker with no network, no `.env`, and the code mounted read-only. | `tests/`, `docker-compose.yml` (includes `tests/compose.yml`) | Before this, every check needed Docker services, and most needed Slack or paid model calls. |
| C14 | Consistency tests: the fix list in `demo/app/faults.py`, `connector/app/messages.py`, `agent/schema-investigate.json`, `agent/prompt-investigate.md` and the oracle `e2e/lib/scenarios.py` must agree; the three component enums of the schema must be equal. | `tests/test_consistency.py` | The same list lives in 5 places by hand. |
| C15 | The "no kind id in `connector/` or `agent/prompt-*.md`" rule is now a test (it was a manual step). It passes today. | `tests/test_consistency.py` | Same rule, now automatic. |
| C16 | `make e2e-scenarios-hermetic`: the demo phase of the scenario test with only `lgtm` and `orders-sync` up. No Slack, no Claude. `make e2e-scenarios-demo` is unchanged (it lives in a locked file). | `Makefile` | The old target needs Slack tokens. |
| D17 | Ruff with its default rules (syntax errors, undefined names, unused imports and variables). 4 old findings are on a baseline list in `pyproject.toml` (all in app code or locked tests, so not fixed here); any new finding fails. No auto-formatting. | `pyproject.toml`, `tests/requirements.txt` | No linter at all before. |
| D18 | Shellcheck (warning level) on the agent, deploy and e2e shell scripts. One old warning in the locked `e2e/deploy_check.sh` is excluded by name. | `Makefile` (`lint`) | The deploy scripts had no checks. |
| E19 | GitHub Actions on every push: `make lint`, `make test`, the lock check (`shasum -c e2e/LOCK.sha256`), compose config, `make build`, `make e2e-demo` with a placeholder `.env`. No secrets are used. Slack and Claude tests stay manual (one Socket Mode connection only). | `.github/workflows/ci.yml` | Nothing ran automatically. |
| F22 | `make help` lists every target, grouped by cost (no cost / Slack and Claude / VM). | `Makefile` | 12 targets were missing. |
| F23 | `make test`, `make lint`. | `Makefile` | One obvious command per check. |
| F24 | `make demo-ready`: stop the connector, wipe the judge state, `make up`, `make reset`, run `scripts/end_state.py`. | `Makefile` | This was done by hand after every test run. |
| F25 | `make gate`: lint, test, then every e2e test in order, then `demo-ready`. Stops at the first failure. | `Makefile` | The pre-deploy test sequence was typed by hand. |
| F26 | `make status HOST=…`: deployed commit, container states, connector health on the VM. | `Makefile` | No way to check a VM in one step. |
| F27 | `make up` builds the agent image and the running services only (`up --build`), not the e2e and unit test images. | `Makefile` | It rebuilt every image, test images too, on each start. |
| — | `.gitignore` ignores `.claude/*` but keeps `.claude/settings.json`, so a shared settings file can be committed. | `.gitignore` | Needed for G28. |

### Checked

- `make test`: 66 passed.
- `make lint`: passes (ruff "All checks passed", shellcheck clean).
- `make e2e-demo` with a `.env` copied from `.env.example` (empty tokens): RUNG 1 PASSED. This is what CI runs.
- `make e2e-scenarios-hermetic` with the same placeholder `.env`: ALL SCENARIO CHECKS PASSED (about 17 min).
- `make status HOST=x`: checked with `make -n` only (no VM here).
- `make gate`, `make demo-ready`: not run (they use Slack and Claude).
- The CI workflow: runs on the first push of this branch (result in GitHub Actions).

### Not done (blocked by a permission check)

| # | What | Why it is not done | What you can do |
|---|---|---|---|
| C11 | Retire the test lock (`e2e/LOCK.sha256`, `e2e/lock.sh`, `e2e/lib/lock.py`, the `check_lock()` calls). | Claude Code's safety check refused it as removing a test-integrity guard. | Do it by hand, or allow it explicitly. Until then the lock stays and CI checks it. |
| C12 | Fix the flaky A3 check of `e2e-ask`: widen the Loki window in `e2e/ask_check.py` from `t_fault - 60` to `t_fault - 360` (dispute in `docs/history/loop/TEST_DISPUTES.md`). | `ask_check.py` is a locked file; changing it needs C11 or a relock. | Make the one-line change, then `make lock` in the same commit. |
| G28 | `.claude/settings.json` that pre-approves the commands agents need. | Claude Code does not let an agent write its own permission rules. | Create the file yourself; the content is below. |

Proposed `.claude/settings.json` (pre-approves every `make` target, including the ones that use
Slack, Claude or the VM, plus `docker compose` and read-only git; denies `make lock`, Docker
volume and prune commands, and reading `.env`):

```json
{
  "permissions": {
    "allow": [
      "Bash(make)", "Bash(make help)", "Bash(make test)", "Bash(make lint)", "Bash(make build)",
      "Bash(make up)", "Bash(make down)", "Bash(make ps)", "Bash(make logs)", "Bash(make reset)",
      "Bash(make incident)", "Bash(make incident:*)", "Bash(make demo-ready)", "Bash(make gate)",
      "Bash(make preflight)", "Bash(make preflight-click)",
      "Bash(make e2e)", "Bash(make e2e:*)", "Bash(make e2e-demo)", "Bash(make e2e-agent)",
      "Bash(make e2e-strict:*)", "Bash(make e2e-ask:*)", "Bash(make e2e-runbook:*)",
      "Bash(make e2e-runbook-discard:*)", "Bash(make e2e-scenarios:*)", "Bash(make e2e-scenarios-demo:*)",
      "Bash(make e2e-scenarios-hermetic:*)", "Bash(make e2e-judges)", "Bash(make e2e-judges-real)",
      "Bash(make e2e-deploy)", "Bash(make e2e-remote:*)", "Bash(make deploy:*)", "Bash(make status:*)",
      "Bash(make bundle)",
      "Bash(docker compose:*)", "Bash(docker ps:*)", "Bash(docker logs:*)", "Bash(docker images:*)",
      "Bash(shasum -a 256 -c e2e/LOCK.sha256:*)",
      "Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)", "Bash(git branch:*)"
    ],
    "deny": [
      "Bash(make lock)", "Bash(bash e2e/lock.sh:*)",
      "Bash(docker system prune:*)", "Bash(docker volume rm:*)", "Bash(docker volume prune:*)",
      "Bash(docker compose down -v:*)", "Bash(docker compose down --volumes:*)",
      "Read(./.env)", "Read(./.env.*)"
    ]
  }
}
```

After adding it, add a line to `CLAUDE.md` "Gotchas" saying which commands are pre-approved.

### Not done (depends on section B)

| # | What | Why |
|---|---|---|
| H29 | Replace the hard-coded paths in `bench/` (about 30 hits of one person's home folder and external drive). | `bench/` exists only on the `bench` branch; bringing it in is section B. |
| H30 | Stop committing the generated results page (`bench/results/page.json`, `*.html`). | Same. |

### Known leftovers

- Locked `e2e/` files still mention `docs/night-plan.md` (now `docs/history/night-plan.md`) and
  `loop/`. They can be updated together with the next relock.
- `docs/build-spec.md` (the frozen hackathon spec) still mentions `loop/CHANGES.md`; it is kept as written.
- The 4 ruff baseline findings and the shellcheck warning are in app code or locked files; remove their
  baseline entries when those files are fixed.
