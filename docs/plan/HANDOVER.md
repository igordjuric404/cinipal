# Handover: build Cinipal overnight

For the implementation agent (a new chat with full access). Written 15 Dec 2026. Read this first, then
`CLAUDE.md`, `docs/plan/PLAN.md` and `docs/plan/TRACKER.md`.

## 1. Your job

Implement the tickets in `docs/plan/tickets/` one after another, without the owner. The owner has delegated every
decision to you: make it, write it in the tracker, move on. Nobody reviews your work before morning except you.
Finish as many tickets as you can, with working, tested code. A ticket that is half done is worse than one
cleanly blocked.

Cinipal is an AI SRE agent in Slack (formerly "Nucipal"; never use the old name). It is being built to parity with
Resolve AI and Traversal, **without enterprise features** (decision D0). The research and the full spec are in
`docs/product/`; each ticket links to the requirements it covers.

## 2. Environment (as of handover)

| What | State |
|---|---|
| Repo | `/Users/igodju/Projects/Personal/cinipal`, branch `main`, remote `origin` = `github.com/igordjuric404/cinipal` (private) |
| Git identity | Set in the repo: `igordjuric404 <23137889+igordjuric404@users.noreply.github.com>`. `gh` active account: `igordjuric404`. |
| Docker | Docker Desktop. Start it with `open -a Docker` when needed. About 115 GB free disk. |
| Other projects on this Docker | `nucipal-core-dev-*`, `ophanix-*` containers and their volumes belong to other projects. Do not touch them. Old `nucipal_*` volumes from before the rename may exist; leave them. |
| Host tools | `python3` (no pytest on the host: run tests with `make test`), `ruff`, `gh`, `codex` 0.177.4 (logged in with ChatGPT; PATH needs `/Users/igodju/.local/opt/node-v24.16.0-darwin-arm64/bin`), `cursor-agent` (not logged in; use `CURSOR_API_KEY` once it exists). |
| Secrets | `.env` in the repo root (git-ignored, mode 600). Set and checked on 2026-12-15 (auth.test ok, all manifest scopes granted, Socket Mode ok): `SLACK_TEAM_DOMAIN=cinipal`, `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`, `STANDIN_SLACK_BOT_TOKEN`, `CINIPAL_KEK_FILE`, `AGENT_BACKEND=codex`. Missing: `CURSOR_API_KEY` (owner's billing issue); switch `AGENT_BACKEND` to `cursor` when it appears. Check `.env` at the start of every ticket: tokens may arrive during the night. Never print, log or commit a secret value; only check whether a key is set. |
| Key-encryption key | `~/.config/cinipal/kek` (32 random bytes, base64, mode 600). `.env` holds only its path. Mount it into the control-plane service as a Docker secret (`secrets:` in compose, file from `${CINIPAL_KEK_FILE}`), read it from `/run/secrets/...`. Never copy it into the repo or an image. |
| Slack | Workspace `cinipal.slack.com`. Apps are created by the owner from `slack/cinipal.manifest.yaml` (full scope set for all P0/P1 tickets, `/cinipal` slash command, DMs) and `slack/incident-tool-standin.manifest.yaml`. Do not change the manifest scopes without writing it in the tracker's "Needs your attention" (a scope change needs the owner to reinstall). |
| Model runtime | Benchmarks: Cursor subscription only (M13-07, waits for the key). Verification now: Codex (M13-08). Until M13-08 is done, agent turns cannot run live; use `AGENT_MODE=replay` for anything that needs a turn. |

## 3. The loop, per ticket

Pick the next ticket: run `python3 -I scripts/plan.py --write` and take the first entry of "Ready to start" in
`TRACKER.md` (P0 before P1, then ticket ID). Follow the [build order in PLAN.md](PLAN.md#order-and-parallel-tracks):
M01 schema and M06 redaction before legacy import, M01 queue and recovery, then M04 identity, M02 connections and
M17 egress for the M05 Grafana path. M13-08 → M13-07 is a parallel track. Prove M03 on the demo before real
writes; finish M09-15 before vendor adapters and M08 shadow verification before live paging.

1. Set `status: in-progress` in the ticket file.
2. **Write the implementation spec yourself.** Read the ticket, the requirement lines it cites (grep the REQ id in
   `docs/product/spec/`), and the code it touches. Append `## Implementation spec` to the ticket: files to create
   or change, functions and their signatures, tables and migrations, config keys, the exact tests to write, and
   the commands to run. Concrete enough that a smaller model can follow it without guessing.
3. **Hand it to a Haiku subagent** (`model: haiku`) to implement. Give it the ticket path, the spec section and
   the repo rules (`CLAUDE.md`). One ticket per subagent. Tell it to run `make test` and `make lint` before it
   reports.
4. **Review the diff yourself** (`git diff`): correctness against the acceptance criteria, security (no secret in
   code or logs, the agent stays read-only, writes only after the policy engine allows them), tests that really
   test, no edits outside scope, docs updated. Send fixes back to the same subagent until it is right. Do not
   accept "tests pass" without reading the tests.
5. **Test.** Always: `make test`, `make lint`. When the ticket touches running services: `make up` and the
   relevant check (`docker compose run --rm e2e demo_check.py`, the ticket's new script). When Slack tokens exist:
   the e2e target the ticket names (e.g. `make e2e AGENT=replay`). After any e2e target, run `make up` again
   (CLAUDE.md, Gotchas).
6. **Close it.** Tick the acceptance criteria in the ticket, set `status: done`, add one activity-log line to
   `TRACKER.md`, run `python3 -I scripts/plan.py --write` (must print OK).
7. **Commit**: one commit per ticket, message `<ticket id>: <title>`. No Co-Authored-By or "Generated with" lines.
8. **Push** after the last ticket of an epic is done (`git push origin main`). If CI fails, fix it next.

If a ticket cannot be finished (missing token, external account, broken dependency): set `status: blocked`, write
why and what is needed under `## Notes`, log it, commit what is clean, and move to the next ready ticket. If a
ticket is too big, split it into new ticket files (same front-matter format, next free numbers, move the REQ ids,
keep `make plan` green).

You may run two implementers in parallel on tickets of different epics that touch different files. Use separate
git worktrees, review each, and merge one at a time. Never two tickets that touch the same module.

## 4. Rules that matter most

- Every decision is already made (TRACKER.md "Decided", details in DECISIONS.md). Ticket notes marked
  `Default (applies unless the owner objects)` are decisions too: apply them. A new question: decide, write it
  in the ticket's Notes and the activity log, continue.
- The agent (the model inside an agent turn) never writes. Plain code runs actions, after the policy engine.
- Locked files (`e2e/`, `agent/fixtures/`, `deploy/sim/`) may change when a ticket needs it: run `make lock` and
  log which file and why. Prefer additive, backward-compatible changes.
- No incident kind id in `connector/` or `agent/prompt-*.md` (`tests/test_consistency.py`).
- No enterprise features. If a ticket drifts into teams, SSO, service accounts, BYOC, gateways or billing, cut it.
- Third-party services: test against the mocks from M09-15 (built from official API specs) and local stand-ins
  (kind, OpenSearch, LocalStack, Tempo, Mimir). No real vendor accounts exist.
- **Codex always runs `gpt-6-luna`.** Pass `-m gpt-6-luna` on every `codex exec` or `codex resume`; the global
  default model is different. The repo hook blocks any other model.
- **Codex is verification-only.** Never run a benchmark, eval suite, `make gate` or a multi-scenario agent run on
  Codex. Allowed: `make preflight`, `make e2e-agent`, one single-incident run. The repo hook
  `.claude/hooks/no_codex_benchmark.py` blocks the rest, and M13-08 adds the same refusal in Cinipal's code.
  Do not disable, edit around or bypass either guard. If a benchmark is needed and only Codex exists, skip it
  and write it in the morning report.
- Benchmarks (eval runs with real model calls) run on the Cursor subscription with composer and grok models.
  Run them rarely (after an M07 or M13 change, at most once an hour) and only on the hard subset of 20–30
  scenarios, never the whole suite.
- Keep `make test` fast and free of network access.

## 5. Morning report

Before you stop (or when the ready list is empty), write `docs/plan/REPORT-<date>.md`: tickets done, blocked (with
what they need), decisions you made, anything that needs the owner (tokens, Slack reinstall, a risk), and the
state of CI. Rebuild the review page if possible:
`python3 scripts/plan_review.py <template> .artifact-drafts/plan-review.html` (template from the
wonderful-artifacts skill's `create-draft.mjs`). Commit and push.

## 6. Prompt to start the implementation chat

> You are the Cinipal build agent. Work in `/Users/igodju/Projects/Personal/cinipal`. Read
> `docs/plan/HANDOVER.md` and follow it exactly, starting now and continuing until no ticket is ready. Write each
> ticket's implementation spec yourself, have Haiku subagents implement, review their code, test, commit, and
> push after each epic. Make every decision yourself and record it in the tracker.
