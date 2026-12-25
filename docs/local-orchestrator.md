# Cinipal Local Devin CLI Orchestrator

Run `docs/plan/TRACKER.md` tickets locally on your machine using **Devin CLI + free local SWE-2.1**, keeping weekly cloud ACU quota for escalations only.

## 1. Prerequisites (One-Time Setup on Your Machine)

1. **Pull latest `main`** and make sure your working tree is clean:
   ```bash
   git checkout main && git pull origin main && git status
   ```
2. **Docker Desktop** is running (needed for `make lint` and `make test`).
3. **Verify exact SWE-2.1 model slugs** in your installed Devin CLI (note: **do not** use SWE-2.1 Ultrafast, which is billed):
   ```bash
   python3 scripts/local_orchestrator.py discover-models
   ```
   Pass the exact slugs via `--standard-model`, `--large-model`, and `--risky-model` if they differ from the defaults (`swe-2-1-medium`, `swe-2-1-high`, `swe-2-1-max`).
4. **No host pip installs needed:** `scripts/local_orchestrator.py` uses Python 3.12 standard library only.

## 2. Quickstart

Inspect what is ready and how tickets will be routed:
```bash
python3 scripts/local_orchestrator.py status
python3 scripts/local_orchestrator.py run --dry-run --workers 3
```

Run a single parallel batch first to verify your local setup:
```bash
python3 scripts/local_orchestrator.py run --workers 2 --once
```

Run continuously (default: 3 parallel worktree workers, push to `origin/main` after each completed epic):
```bash
python3 scripts/local_orchestrator.py run --workers 3 --push-cadence epic
```

## 3. Scoping the Run to Certain Epics

Exclude whole epics from scheduling, or restrict the run to a few epics — e.g. to keep the local run off the frontend epic `M04` while a cloud session works on it:

```bash
python3 scripts/local_orchestrator.py run --workers 3 --exclude-epic M04
python3 scripts/local_orchestrator.py run --workers 3 --exclude-epic M04,M07
python3 scripts/local_orchestrator.py run --workers 3 --only-epic M01 --only-epic M02
python3 scripts/local_orchestrator.py status --exclude-epic M04   # preview the filtered scope
```

- Excluded/out-of-scope tickets are never dispatched; they show up as `SKIP`/`HOLD` lines in `run --dry-run` and `status`.
- **Changing the scope does not interrupt running work.** Workers already in flight always finish; the filter only gates which *new* tickets get picked. To change the scope of an already running orchestrator without restarting it, write `.local-orchestrator/epic-filter.json` — it is re-read before every scheduling pass and overrides the CLI flags:
  ```json
  {"exclude_epics": ["M04"], "only_epics": null}
  ```
  Write `{}` to clear all filtering, or delete the file to go back to the CLI flags.

## 4. Human-Review Checkpoints

A continuous run pauses scheduling at three safety boundaries and writes its normal `REPORT-<date>.md` before exiting:

1. **`m01-durable-recovery`** — after `M01-04` integrates. Inspect the DBOS kill-mid-step/restart evidence before resuming.
2. **`external-writes`** — before `M03-08` is dispatched. This is the release gate for real external writes.
3. **`live-paging`** — before `M08-10` is dispatched. This is the gate before live paging behavior can be enabled.

Already-running workers are allowed to finish and integrate, but no new tickets are scheduled after a checkpoint is reached. To resume past a before-dispatch checkpoint after reviewing the report, pass its name explicitly:

```bash
python3 scripts/local_orchestrator.py run --workers 3 --exclude-epic M04 --exclude-epic M12 \
  --allow-checkpoint external-writes
python3 scripts/local_orchestrator.py run --workers 3 --exclude-epic M04 --exclude-epic M12 \
  --allow-checkpoint live-paging
```

The M01 checkpoint does not need an allow flag on the next run because `M01-04` is already done; it can be explicitly bypassed only as `--allow-checkpoint m01-durable-recovery` when testing the orchestrator itself.

## 5. Model Routing & Escalation Policy

| Ticket class | Tickets | Local model | Escalation |
|---|---|---|---|
| **Risky core** | M01 queue & crash recovery (`M01-02`, `M01-03`, `M01-04`, `M01-06`), M06 redaction (`M06-*`), M03 write gate (`M03-*`) | Free local **SWE-2.1 Max** (`--risky-model`) | Retry once locally with failure log + diff summary; escalate to cloud **only after 2 local failures** |
| **Standard (L/XL)** | All other `size: L` / `XL` tickets | Free local **SWE-2.1 High** (`--large-model`) | Retry once locally; escalate after 2 local failures |
| **Standard (S/M)** | All other `size: S` / `M` tickets | Free local **SWE-2.1 Medium** (`--standard-model`) | Retry once locally; escalate after 2 local failures |

- **Timeout:** Each worker attempt is killed (entire process group) after 60 minutes (`--timeout 3600`).
- **`--once` exit status:** A single-pass run exits non-zero when any ticket attempt in that pass fails or times out, even if the ticket still has retry budget remaining.
- **On 2nd failure:** The ticket is marked `needs-attention` in `.local-orchestrator/state.json`, its worktree `.worktrees/<ticket-id>` is preserved for inspection, and a self-contained escalation bundle is written to `.local-orchestrator/runs/<UTC>/escalations/<ticket-id>/`.
- **Weekly cloud ACU cap (100 ACU):** Local SWE-2.1 runs consume 0 ACUs. When you hand an escalated ticket to a cloud session, record its ACU spend so the cap is tracked:
  ```bash
  python3 scripts/local_orchestrator.py record-cloud-acu M01-04 12.5 --note "cloud session"
  ```
- **Retry after manual fix:**
  ```bash
  python3 scripts/local_orchestrator.py reset-ticket M01-04 --reason "manual fix applied"
  ```

## 6. How Parallelism, Docker Safety & D6 Commits Work

- **Scheduling:** Always reads `scripts/plan.py` `ready()`, sorted by `(priority, id)`. Enforces **at most 1 active worker per epic** and **no overlapping shared core directories** (`connector/app/`, `api/`, `db/`, `gateway/`, `control/`, `docs/plan/`).
- **Worktrees:** Each worker runs headless in `.worktrees/<ticket-id>` on branch `work/<ticket-id>` with:
  ```text
  devin -p --prompt-file <prompt> --model <slug> --permission-mode bypass --respect-workspace-trust false --export <atif.json>
  ```
- **Diff guardrails:** Before integrating, the orchestrator rejects any diff touching `.env`/credentials, `docs/plan/TRACKER.md`, paths outside the repo, or locked files (`e2e/`, `agent/fixtures/`, `deploy/sim/`) unless the ticket explicitly authorizes a lock update.
- **Serialized integrator (`.local-orchestrator/integrate.lock`):** One ticket integrates at a time — rebase onto `main`, set `status: done`, append `TRACKER.md` Activity log, run `python3 -I scripts/plan.py --write`, run serialized `plan.py`, `e2e/LOCK.sha256`, `make lint`, and `make test` (avoiding Docker `cinipal-unit:latest` tag/container collisions), squash-commit one D6 commit (`<ticket-id>: <title>`) onto `main`, remove the worktree, and push on epic completion (`--push-cadence epic|ticket|never`).

## 7. Automated Local Review Pass (SWE-2.1 Max)

After tickets land on `main`, the orchestrator automatically runs a local `devin -p` code review pass on free **SWE-2.1 Max** (`--review-model swe-2-1-max`):

- **When it triggers:**
  - **Immediately** after any **big** (`size: L` / `XL`) or **risky-core** (`M01` queue/recovery, `M03` write gate, `M06` redaction) ticket integrates.
  - **Batched** after every **3 smaller (`S`/`M`) standard tickets** (`--review-every 3`).
- **How it runs safely:** Runs serialized under `.local-orchestrator/integrate.lock` in an isolated temporary worktree (`review/<id>`). If the reviewer finds real bugs or missing tests and edits files, the changes must pass the exact same diff guardrails (pre-stage credential check, no `TRACKER.md`, no locked files) and full verification gate (`plan.py`, `LOCK.sha256`, `make lint`, `make test`) before being squash-committed to `main` as `review: fix findings for <ticket-ids>`. If clean, no extra commit is created.
- **On-demand / flags:**
  ```bash
  # Review any pending unreviewed tickets now
  python3 scripts/local_orchestrator.py review

  # Customize batch size or disable automated reviews
  python3 scripts/local_orchestrator.py run --workers 3 --review-every 4
  python3 scripts/local_orchestrator.py run --workers 3 --no-review
  ```

## 8. Crash Recovery & Handover Reports

- **Crash-safe state:** `.local-orchestrator/state.json` (git-ignored) is written atomically (`fsync` + `os.replace`). On restart after a crash or `Ctrl-C`, dead `running` workers are reconciled automatically without losing attempt counts.
- **Logs & ATIF exports:** Stored per run under `.local-orchestrator/runs/<UTC>/` (prompt, stdout/stderr log, ATIF `--export` JSON, check logs, escalation bundles, and `REPORT-<date>.md`).
- **Handover reports include resets:** every `reset-ticket --reason ...` is preserved in the ticket's reset history and listed under `## Reset Tickets`, including the error that was cleared.
- **Generate a handover report anytime:**
  ```bash
  python3 scripts/local_orchestrator.py report --output docs/plan/REPORT-$(date -u +%Y-%m-%d).md
  ```
