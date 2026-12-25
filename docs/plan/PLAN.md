# Implementation plan: Cinipal to Resolve AI / Traversal parity

Written 15 Dec 2026. This plan takes Cinipal from today's demo to the full product described in
[docs/product/](../product/README.md). Progress, open questions and the activity log are in
[TRACKER.md](TRACKER.md). Open decisions are explained in [DECISIONS.md](DECISIONS.md). Every ticket is a
file under [tickets/](tickets/).

## 1. What "done" means

The deep spec lists 1 915 requirements ([docs/product/spec/](../product/spec/)). The gap maps
([docs/product/gaps/](../product/gaps/)) mark 41 as done today and 124 as not applicable to Cinipal (vendor
marketing, pricing, company facts). That leaves 1 750 open.

**No enterprise features** (owner decision, 15 Dec 2026). Cinipal is a self-hosted product for one company: one
org, one Slack workspace, two roles, people sign in, personal API keys. Out of scope: SSO/SAML/SCIM and directory
sync, teams and groups, fine-grained access per connection, extra roles, service accounts, dedicated/BYOC/VPC
installs, customer-managed keys, data residency, the in-network gateway, compliance exports (SIEM/OCSF), billing.
That removes 322 requirements; [scope.csv](scope.csv) lists all 1 750 with their scope and a reason.

The plan is done when each of the **1 428** in-scope requirements is built (its ticket is `done`) or dropped by a
recorded decision in the tracker.

| Priority | In scope | Excluded (enterprise) | Ticketed now | When |
|---|---|---|---|---|
| P0 platform base | 71 | 0 | yes | Phase 1 |
| P1 core parity | 561 | 53 | yes | Phase 2 (a few early slices in Phase 1 and 3 epics) |
| P2 differentiators | 698 | 158 | no | Ticketed at the start of Phase 3 |
| P3 long tail | 98 | 111 | no | Ticketed at the start of Phase 4 |

The 685 P0 and P1 requirements are listed one per row in [requirements.csv](requirements.csv) with their epic and
scope. `make plan` fails if an in-scope one is in no live ticket or in two, or if an enterprise one is in a live
ticket. Tickets left with only enterprise requirements have `status: dropped`.

## 2. How the work is organised

**Parent tickets with sub-tickets, not standalone tickets.** 685 requirements as single tickets would be too
small to build or review one at a time, and many share one data model or one code path (for example 93 of them
are the policy engine). So:

- **Epic** (parent): one of the 20 master epics M01–M20 from the
  [gap blueprint](../product/gap-blueprint.md#3-master-epics). File `tickets/M<NN>-<slug>/EPIC.md`: goal, child
  list, exit criteria, what is left for later phases.
- **Ticket** (child): one buildable unit, 1 to 5 days for one engineer, usually 3 to 12 requirements that touch
  the same component. File `tickets/M<NN>-<slug>/M<NN>-<KK>-<slug>.md`, numbered in build order. Each has
  goal, current state with file paths, scope, acceptance criteria, tests, the full requirement text, and notes.
- **Requirement**: `REQ-<AREA>-NNN` from the spec. Every P0/P1 requirement belongs to exactly one ticket.

P2 and P3 work is planned at epic level here and gets tickets later (rolling wave). By then the platform base
exists and the tickets can name real modules instead of planned ones.

## 3. Phases

Sizes are for one engineer: S under 1 week, M 1–3 weeks, L 3–6 weeks, XL over 6 weeks.
Dependencies come from the ticket front matter; the board in the tracker shows them per ticket.

### Phase 1 — Platform base

Goal: the current happy path runs on a real platform. State lives in Postgres, every read and write goes
through the tool layer and the policy engine, people sign in to a web app, and any alert source can start an
investigation.

| Epic | Size | Starts after |
|---|---|---|
| M01 State store and durable runs | L | — |
| M02 Tool layer and connector framework | XL | M01 |
| M03 Policy engine and approval lifecycle | L | M01, M02 |
| M04 Web app shell, sign-in, roles | XL | M01 |
| M05 Alert ingestion and triggers | M | M01 queue, M02 connections, M04 identity, M17 egress |
| M06 Audit log and redaction before storage | L | M01 |
| M17 early slice: TLS, egress allow list and sandbox basics for Cinipal's own services | M | M02 |

Exit criteria:
- [ ] `make incident` → alert → investigation → Approve → fix → verify runs through the new path.
- [ ] A connector restart keeps pending approvals; old buttons still work or say why not.
- [ ] The demo proves M03 is the only write decision gate: restart, duplicate approval, revoked permission and unknown outcome are covered before enabling any real write.
- [ ] Every agent read is recorded as evidence and can be reopened from the run view.
- [ ] No credential reaches the agent container.
- [ ] `make test`, `make lint` and the locked e2e suite pass unchanged.

### Phase 2 — Core parity

Goal: what a buyer checks first. Real integrations, triage and shadow mode, structured investigations, a
knowledge loop, the API and MCP server, metering and an eval harness.

| Epic | Size | Starts after |
|---|---|---|
| M07 Investigation core v2 | L | M02 |
| M08 Triage and primary on-call | XL | M03, M05, M07 |
| M09 Core integrations | XL | M02, M03 |
| M10 Knowledge v2 | L | M01, M03 |
| M11 Surfaces: REST, SSE, MCP, Slack v2 | L | M04, M07 |
| M12 Metering, limits, analytics v1 | L | M01, M04 |
| M13 Evals and models | L | M07 |
| M14, M15, M18 early slices (P1 items only) | S each | their parents |

Exit criteria:
- [ ] A team connects Grafana, Kubernetes, GitHub and PagerDuty from the web app and sees health for each.
- [ ] A week in shadow mode gives a decision log with "would close / would escalate" and feedback.
- [ ] Live paging stays disabled until human approval and the existing paging timeout fallback are proven together.
- [ ] Investigations show hypotheses, a causal chain, a timeline and citations that reopen their queries.
- [ ] Coding agents can start and read investigations over MCP.
- [ ] The eval harness scores every fault kind and reports accuracy, time and cost per run.

### Phase 3 — Differentiators (P2, ticketed at phase start)

M14 World model (XL), M15 Workers, tasks, issues (L), M16 Change risk and self-healing (XL), M17 Deployment
hardening (L: TLS, encryption at rest, sandbox, Helm chart; the in-network gateway is excluded), M18 More surfaces
and sources (L). 698 in-scope requirements.

Exit: dependency graph and baselines feed investigations; scheduled tasks and Issues work; PR risk checks and
deploy watch run; Cinipal runs with TLS and encrypted storage; Teams works.

### Phase 4 — Long tail (P3 core, ticketed at phase start)

98 in-scope P3 requirements across the existing epics: coding-agent plugins, long-tail integrations, retention
controls, polish. M19 Enterprise identity and M20 Enterprise deployment and commercial are **not built**
(enterprise, owner decision 15 Dec 2026).

### Order and parallel tracks

1. Build the M01 schema and M06 redaction before importing legacy state (M01-06). M13-08 → M13-07 can run in parallel.
2. Build the M01 queue and crash recovery. Schema-only work does not have to wait for the legacy import.
3. Bring together M04 identity, M02 connections and M17 deny-by-default egress for the M05 Grafana alert path.
4. Prove the M03 policy gate and recovery path on the demo before enabling real writes.
5. Build M09-15 mocks before vendor adapters, including PagerDuty. Run M07 investigations, M12 metering and M13 evals alongside M09–M11 expansion as their ticket prerequisites land. M08 runs in shadow before any live paging.

Redact before import or persistence. The verifier reads the stored redacted result, not just its hash. Purge raw evidence copies from Postgres and agent volumes 24 hours after close; citation summaries are separate from both the raw evidence and the 30-day audit and Action History records (D11).

## 4. Working rules

### Definition of ready (before a ticket moves to `in-progress`)
- Its `depends_on` tickets are `done`, or the dependency is explicitly stubbed and the ticket says how.
- Every decision it waits on (`Waits on decision Dn` in its notes) is in the tracker's "Decided" table.
- Its `Default (applies unless the owner objects)` notes are applied, or the owner changed them.

### Definition of done
- Every acceptance criterion is checked off in the ticket file.
- Unit tests in `tests/` cover the new code; `make test` and `make lint` pass.
- Locked files (`e2e/`, `agent/fixtures/`, `deploy/sim/`) are unchanged unless the ticket needs a change
  (in which case run `make lock` and log which file changed and why in the tracker, decision D5). New end-to-end
  checks go in new, unlocked files.
- `CLAUDE.md`, `README.md` and the docs say how the new part works when that changes (commands, state, gotchas).
- No secrets in code, logs or tickets. Only synthetic data and the test Slack workspace.
- The ticket's status is `done`, `make plan` passes, and the activity log has a line.

### Status values
`todo` → `in-progress` → `review` → `done`. Also `blocked` (waiting on another ticket or system),
`needs-attention` (waiting on the owner's decision) and `dropped` (decided not to build; give the reason in the
log). Change the `status:` line in the ticket file, then run `make plan`.

### Repository rules that apply to all plan work
- The build agent commits one ticket per commit on `main` after its tests pass, with message
  `<ticket id>: <title>` (decision D6; see `CLAUDE.md` and `HANDOVER.md`). Never commit `.env` or other secrets.
- Locked files (`e2e/`, `agent/fixtures/`, `deploy/sim/`) may change when a ticket needs it: prefer additive,
  backward-compatible changes, run `make lock`, and add a line to the tracker's activity log saying which file
  changed and why (decision D5).
- The agent stays read-only. Writes happen only in plain code, after the policy engine allows them.
- No incident kind id in `connector/` or `agent/prompt-*.md` (`tests/test_consistency.py`).

## 5. Updating the plan
- `make plan` rebuilds the board in `TRACKER.md` from the ticket files and checks that every P0/P1 requirement
  is in exactly one ticket, every status is valid, every dependency names an existing ticket (not a whole
  epic) and there are no dependency cycles. The board lists the tickets ready to start and the tickets
  waiting on each open decision. `make test` runs the same check
  without writing (`tests/test_plan.py`).
- A new requirement or a split ticket: add or edit ticket files, then `make plan`.
- Starting Phase 3 or 4: add that phase's in-scope rows (`scope.csv`, scope `core`) to `requirements.csv`, then
  write the tickets with the same template (`tickets/M01-state-store/M01-01-*.md` is an example).

### Review page
`python3 scripts/plan_review.py <template.html> .artifact-drafts/plan-review.html` builds one HTML page of the
whole plan (decisions, ready tickets, every epic and ticket, scope) from the ticket files. The template comes from
the wonderful-artifacts skill (`create-draft.mjs`). The output is not committed.

## 6. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| The new tool path breaks the locked e2e suite | Phase 1 cannot exit | Keep the demo endpoints as one connector; run the locked suite after every M02/M03 ticket |
| Scope grows with every vendor launch | The plan never ends | New requirements go into the tracker as P2 unless they block a Phase 1–2 exit |
| One model provider (Claude subscription token) | Cost and rate limits for evals and triage | M13 adds API key and Bedrock options; decide early (tracker decision D2) |
| Real integrations need real accounts | Cannot test Datadog, PagerDuty and others | Contract tests against recorded responses; a test account per vendor where free tiers exist |
| Web app and API exposed beyond localhost | Security exposure | Auth and TLS land in M04 and M17 before any port leaves 127.0.0.1 |
