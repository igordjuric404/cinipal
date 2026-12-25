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
   Pass the exact slugs via `--standard-model`, `--large-model`, and `--risky-model` if they differ from the defaults (`swe-2.1-medium`, `swe-2.1-high`, `swe-2.1-max`).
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

## 3. Model Routing & Escalation Policy

| Ticket class | Tickets | Local model | Escalation |
|---|---|---|---|
| **Risky core** | M01 queue & crash recovery (`M01-02`, `M01-03`, `M01-04`, `M01-06`), M06 redaction (`M06-*`), M03 write gate (`M03-*`) | Free local **SWE-2.1 Max** (`--risky-model`) | Retry once locally with failure log + diff summary; escalate to cloud **only after 2 local failures** |
| **Standard (L/XL)** | All other `size: L` / `XL` tickets | Free local **SWE-2.1 High** (`--large-model`) | Retry once locally; escalate after 2 local failures |
| **Standard (S/M)** | All other `size: S` / `M` tickets | Free local **SWE-2.1 Medium** (`--standard-model`) | Retry once locally; escalate after 2 local failures |

- **Timeout:** Each worker attempt is killed (entire process group) after 25 minutes (`--timeout 1500`).
- **On 2nd failure:** The ticket is marked `needs-attention` in `.local-orchestrator/state.json`, its worktree `.worktrees/<ticket-id>` is preserved for inspection, and a self-contained escalation bundle is written to `.local-orchestrator/runs/<UTC>/escalations/<ticket-id>/`.
- **Weekly cloud ACU cap (100 ACU):** Local SWE-2.1 runs consume 0 ACUs. When you hand an escalated ticket to a cloud session, record its ACU spend so the cap is tracked:
  ```bash
  python3 scripts/local_orchestrator.py record-cloud-acu M01-04 12.5 --note "cloud session"
  ```
- **Retry after manual fix:**
  ```bash
  python3 scripts/local_orchestrator.py reset-ticket M01-04
  ```

## 4. How Parallelism, Docker Safety & D6 Commits Work

- **Scheduling:** Always reads `scripts/plan.py` `ready()`, sorted by `(priority, id)`. Enforces **at most 1 active worker per epic** and **no overlapping shared core directories** (`connector/app/`, `api/`, `db/`, `gateway/`, `control/`, `docs/plan/`).
- **Worktrees:** Each worker runs headless in `.worktrees/<ticket-id>` on branch `work/<ticket-id>` with:
  ```text
  devin -p --prompt-file <prompt> --model <slug> --permission-mode bypass --respect-workspace-trust false --export <atif.json>
  ```
- **Diff guardrails:** Before integrating, the orchestrator rejects any diff touching `.env`/credentials, `docs/plan/TRACKER.md`, paths outside the repo, or locked files (`e2e/`, `agent/fixtures/`, `deploy/sim/`) unless the ticket explicitly authorizes a lock update.
- **Serialized integrator (`.local-orchestrator/integrate.lock`):** One ticket integrates at a time — rebase onto `main`, set `status: done`, append `TRACKER.md` Activity log, run `python3 -I scripts/plan.py --write`, run serialized `plan.py`, `e2e/LOCK.sha256`, `make lint`, and `make test` (avoiding Docker `cinipal-unit:latest` tag/container collisions), squash-commit one D6 commit (`<ticket-id>: <title>`) onto `main`, remove the worktree, and push on epic completion (`--push-cadence epic|ticket|never`).

## 5. Three Human Approval Checkpoints

When a checkpoint trigger completes, the orchestrator stops admitting gated tickets and writes a summary under `.local-orchestrator/checkpoints/<gate>.md`.

| Gate | Alias | Trigger | Blocks until approved |
|---|---|---|---|
| `checkpoint_1_m01_recovery` | `1` / `m01` | `M01-04` is `done` | Post-M01 tickets depending on durable queue/recovery (`M06-01` and `M06-02` are **never** blocked) |
| `checkpoint_2_m03_writes` | `2` / `m03` | `M03-03`, `M03-08`, `M03-09` are `done` | Non-M03 tickets/adapters depending on M03 write enforcement/execution |
| `checkpoint_3_live_paging` | `3` / `m08` | `M08-10` (shadow mode) is `done` | Live paging activation (requires 1-week shadow evidence) |

Approve a gate once verified:
```bash
python3 scripts/local_orchestrator.py approve 1 --note "M01 crash recovery verified"
```

## 6. Crash Recovery & Handover Reports

- **Crash-safe state:** `.local-orchestrator/state.json` (git-ignored) is written atomically (`fsync` + `os.replace`). On restart after a crash or `Ctrl-C`, dead `running` workers are reconciled automatically without losing attempt counts.
- **Logs & ATIF exports:** Stored per run under `.local-orchestrator/runs/<UTC>/` (prompt, stdout/stderr log, ATIF `--export` JSON, check logs, escalation bundles, and `REPORT-<date>.md`).
- **Generate a handover report anytime:**
  ```bash
  python3 scripts/local_orchestrator.py report --output docs/plan/REPORT-$(date -u +%Y-%m-%d).md
  ```
