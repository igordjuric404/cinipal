# Decisions

Every open question raised in the tickets, grouped. Written 15 Dec 2026 from the 271 `QUESTION:` notes the
ticket authors raised.

- **Cross-cutting decisions (D2–D5, D7–D22)** need the owner: they shape several tickets. Each lists options,
  a recommended default, the tickets that wait on it, and the ticket lines it came from. The short list with
  status is in [TRACKER.md](TRACKER.md#needs-your-attention). D1 and D6 are only in the tracker.
- **Ticket-local questions** have a default the ticket author applies unless the owner objects. Each ticket
  quotes its default in `## Notes` as `Default:`.

Key format: `M01-02:58` is line 58 of ticket M01-02 when the question was raised; `EPIC/M01:52` is a line in
that epic's EPIC.md.

## Cross-cutting decisions


Twenty entries: four merge into existing D2-D5 (no new id), sixteen new (D7-D22). D1 and D6 have no overlapping questions.

### D2 (existing, merged): model access, cost basis, data terms
- **Question:** Keep the Claude subscription token only, or also allow API keys or Bedrock? That decides whether any dollar cost basis exists and whether a customer data path is approved.
- **Options:** (a) subscription only, cost shown as tokens and turns; (b) subscription plus estimated dollars from a price table, labelled "estimated"; (c) API or Bedrock path with real billing, and the `finish()` guard in `agent/bin/cinipal-agent` changed.
- **Recommended:** (a) for the first release. It matches the current guard, and no data-terms or ZDR position is established for subscription use (M15-01).
- **Waits:** M12 (cost), M13 (guard, data terms), M15-01, M17-03.
- **Covers:** `EPIC/M13:45`, `EPIC/M12:66`, `M12-03:57`, `M12-03:58`, `M13-01:51`, `M15-01:55`, `M17-03:56`
- **Owner sign-off:** yes (D2 is already open in the tracker).

### D3 (existing, merged): control-plane package and web-shell hosting
- **Question:** Are the `control/` package, FastAPI as the first control-plane service, and port 127.0.0.1:3100 the right home for the web shell (D3 proposes React + Vite served by FastAPI)?
- **Options:** (a) one `control/` FastAPI service serves the built React app on 3100; (b) a separate front-end container; (c) a different package name.
- **Recommended:** (a), as D3 proposes. Reason: M04 and M05 then share one service and one port.
- **Waits:** M04-01, M05-01.
- **Covers:** `M04-01:94`, `M05-01:64`
- **Owner sign-off:** only through D3.

### D4 (existing, merged): job execution and queues
- **Question:** Postgres queue (blueprint decision 4, option 1) or Temporal? Also: should parallel tests run in the job queue or the per-channel queue?
- **Options:** (a) Postgres queue; (b) Temporal worker, which replaces M01-02 and needs new designs for M01-03/04; (c) hybrid.
- **Recommended:** (a), the Postgres queue — specifically **DBOS Python** (MIT) on the existing Postgres instance (see D25). Reason: it stays on Postgres with no second datastore, covers durable steps (`M01-02`), background tasks and crash recovery (`M01-04`), and schedules (`M15-05`), and keeps Cinipal's evidence ledger and unknown-write rule on top. Parallel tests get their own lane so they never wait behind a same-channel turn.
- **Waits:** M01-02, M01-03, M01-04, M07-02, M15-05.
- **Covers:** `EPIC/M01:52`, `M01-02:58`, `M07-02:62`
- **Owner sign-off:** yes (decided; library choice recorded in D25).

### D5 (existing, merged): locked tests and the e2e lock
- **Question:** May a change renew `e2e/LOCK.sha256` (with a reason in the log), or must the work stay off locked files?
- **Options:** (a) avoid locked files and renew nothing; (b) make additive, backward-compatible edits and renew the lock only with owner sign-off; (c) renew freely.
- **Recommended:** (a) by default, and (b) only when unavoidable. Concretely: keep `action_id` (M06-01), keep `GET /events` behind a flag rather than removing it (M06-09), keep replay fixtures unchanged and make new schema fields optional (M11-03, EPIC/M11), keep the 7 GiB gate (M09-14), and leave `scenarios.py` unchanged (EPIC/M13). For M04-06, the locked scripts send no identity headers today, so enforce the new check only outside `E2E_TEST_HOOKS`.
- **Waits:** M04-06, M06-01, M06-09, M07 (EPIC), M09-14, M11-03, M11 (EPIC), M13 (EPIC).
- **Covers:** `EPIC/M07:61`, `EPIC/M11:66`, `M11-03:58`, `EPIC/M13:44`, `M06-01:55`, `M06-09:51`, `M04-06:84`, `M09-14:54`
- **Owner sign-off:** yes (D5 is open).

### D7: service layout and runtime boundaries
- **Question:** Do new capabilities go into new services (`control/`, `api/`, `gateway/`), or in-process inside the existing connector and tool server? Who owns the generic MCP client, and is the Docker-socket holder acceptable?
- **Options:** (a) one `control/` service, in-process credential injection and OIDC refresh until M17, a separate outbound `gateway/` in M17, and the connector socket accepted as a documented exception until then; (b) a new container per concern now; (c) everything stays in `connector/`.
- **Recommended:** (a). Reason: it adds the fewest moving parts now, and M17 is the milestone for the outbound-only gateway. The MCP client belongs to M09 (the blueprint owner), and M11 consumes it through the tool layer.
- **Waits:** M02-04, M09-08, M11-01, M11-11, M17-02, M17-04, EPIC/M11, EPIC/M17.
- **Overlaps:** D3 (control/ package, see above).
- **Covers:** `M02-04:57`, `EPIC/M11:65`, `M11-11:53`, `M11-11:54`, `M09-08:57`, `M11-01:55`, `EPIC/M17:55`, `EPIC/M17:56`, `M17-02:54`, `M17-04:54`

### D8: Slack app surface (scopes, events, slash commands)
- **Question:** Does the Slack app ship with the repo manifest's 15 scopes or the spec's 29, and may mention and alert-channel read events count as the exception that REQ-DEP-228 allows?
- **Options:** (a) keep 15, add only what each ticket needs, in one reinstall batch; (b) adopt all 29 spec scopes; (c) defer manifest changes to the end of M11.
- **Recommended:** (a). Reason: least privilege, and the spec list belongs to a different product. Read events needed for the `@Cinipal` flow are allowed and listed as an explicit exception, because the flow cannot work without them. Per-skill slash commands keep one manifest entry each (REQ-KNW-049). The workspace admin's reinstall is a manual step the ticket does not perform.
- **Waits:** M02-09, M10-08, M11-05.
- **Covers:** `EPIC/M11:64`, `M11-05:51`, `M11-05:52`, `M10-08:55`, `M02-09:55`

### D9: who may act (approve, stop, follow up, share) and Slack identity
- **Question:** Who may approve, stop, follow up on, or share an investigation, and what may an unlinked or unconfirmed Slack user do?
- **Options:** (a) the spec as written: the requester may approve if the other rules pass; the requester and admins may stop and follow up; incident-channel mentions are never gated; unknown Slack users are refused; unconfirmed linked users may ask but not approve; no email auto-link; (b) requester may not self-approve; (c) keep today's rule, any non-bot user may click Approve.
- **Recommended:** (a). Reason: REQ-INT-066 names "including the requester", and REQ-WF-046 says every incident-channel mention is answered. Alert-started investigations have no human owner, so only admins follow up on them. Sharing is limited to the creator and admins. Option (c) is the known risk noted in Gotchas and must go.
- **Waits:** M03-11, M03-12, M04-06, M07-09, M10-03, M11-06, M11-07, M12-02, M15-02.
- **Covers:** `M03-11:70`, `M10-03:70`, `M07-09:52`, `M11-07:48`, `M15-02:57`, `M15-02:56`, `EPIC/M15:50`, `EPIC/M15:51`, `M03-12:58`, `M04-06:87`, `M11-06:65`, `M12-02:61`

### D10: roles and role timing
- **Question:** Two organization roles (Admin, Member, as REQ-GOV-146 says) or three (adding Read-only, as the epic says)? Does a key or session pick up a role change immediately?
- **Options:** (a) two roles, matching the requirement text; (b) three roles, with Read-only as Member minus action rights; (c) two now, Read-only later.
- **Recommended:** (a). Reason: the requirement is the contract and the epic is a summary. A key's role is read at call time, so a demotion applies at once. Creating service-account keys is Admin only. A team admin must be Member or higher. The local bootstrap Admin and an OIDC admin both count as Admin. Before M04, admins come from a config list.
- **Waits:** M04-02, M04-03, M04-08, M04-10, M08-01, M11-02, EPIC/M04.
- **Covers:** `EPIC/M04:74`, `M04-02:79`, `M04-03:87`, `M04-08:83`, `M04-10:73`, `M11-02:54`, `M08-01:71`

### D11: retention, audit content and audit visibility
- **Question:** How long raw evidence, learned knowledge and audit or action history are kept, whether audit rows hold content or only references and hashes, and who can see action history?
- **Options:** (a) raw evidence kept 24 h after close (the citation summary is stored separately); audit and action history 30 days; audit holds references and hashes; history is Admin-only; (b) longer raw retention (30 days) and audit content stored; (c) telemetry deleted at close (the current default of 0).
- **Recommended:** (a). Reason: the spec puts "not what was sent, not what came back, not the reason" in audit (REQ-GOV-097), so audit points at the trail rather than copying it. Setting 0 breaks citations (M04-11). Admin-only history follows REQ-VIS-042. The demo `/admin/audit` is exempt from the 30 days.
- **Waits:** M01-05, M03-13, M03-14, M04-09, M04-11, M04-13, M06-04, M06-05, M06-07, M14-01, M17-08, EPIC/M17.
- **Covers:** `M04-09:77`, `M04-09:80`, `M04-11:76`, `M14-01:54`, `M06-07:47`, `M03-13:56`, `M06-04:54`, `M06-05:49`, `M17-08:56`, `EPIC/M17:58`, `M01-05:61`, `M03-14:62`, `M04-13:66`

### D12: REST, MCP and Knowledge Files API conventions and ownership
- **Question:** Base paths and error codes for the API; whether the Knowledge Files API is owned by M10 or M11; pagination limits; MCP URL variants.
- **Options:** (a) `/api/v1` for sessions, investigations and knowledge, `/api/v0` for event logs; 400 `invalid_argument` for bad input (including a non-allowlisted extension and a path outside the roots), 404 for missing or hidden paths, 409 `conflict` for a reused idempotency key with a different body, cursor pagination with 1 to 1000 items; M11 owns the Knowledge Files API, M10 owns only the store; (b) `/v1` as REQ-API-001 says; (c) defer the API.
- **Recommended:** (a). Reason: it follows the epic, the validator-first rule for 400 versus 404, and the spec's cursor rule. M11 builds the Knowledge Files routes because M10-06 already assumes it. `/mcp/v2` is served with a redirect from the trailing-slash form.
- **Waits:** M06-08, M10-06, M11-01, M11-04, M11-09, M11-13, M11-14, EPIC/M10, EPIC/M11.
- **Covers:** `EPIC/M11:62`, `M11-01:54`, `M11-04:58`, `M11-09:55`, `M11-13:65`, `M11-13:66`, `M11-13:67`, `M11-14:56`, `M11-14:57`, `M06-08:63`, `EPIC/M10:70`, `M10-06:72`

### D13: product naming
- **Question:** The spec uses the names Resolve, Traversal, `canvasId`, `canvasUrl`, and `@Resolve /rca`. Which names do tickets, the API and the UI use? Is the guidance file `CINIPAL.md`?
- **Options:** (a) user-facing text says Cinipal, the command is `@Cinipal /rca`, the guidance file is `CINIPAL.md`, and API field names keep the spec's names for parity tests (`canvasId`, adapter later); (b) rename everything to Cinipal names now; (c) keep Resolve names everywhere.
- **Recommended:** (a). Reason: parity tests match the spec, and the product name in the UI should be Cinipal.
- **Waits:** M05-03, M10 (EPIC), M11-03, M11 (EPIC).
- **Covers:** `EPIC/M10:69`, `EPIC/M11:63`, `M11-03:57`, `M05-03:58`

### D14: org-level versus team-level scope (settings, overrides, conflicts)
- **Question:** Which settings are org-level and which are team-level, and when a person is in two teams with different overrides for one tool, which rule wins? Is org-only acceptable for the first M03 release?
- **Options:** (a) org-level by default; team-level only where the spec says "team" (criteria, team overrides); the most restrictive rule wins across teams; org-only accepted for the first M03 release; team overrides shown read-only until M04 teams exist; (b) team-level everywhere; (c) first-come rule.
- **Recommended:** (a). Reason: the most restrictive rule is the safe default, and the spec is silent on conflicts. The paging connection is per org with on-call per team. The org timezone default is UTC.
- **Waits:** M02-08, M03-10, M08-08, M08-11, M12-05, M19-01, EPIC/M03, EPIC/M08, EPIC/M19.
- **Covers:** `EPIC/M08:71`, `M08-08:69`, `M08-11:60`, `M12-05:67`, `EPIC/M03:66`, `M02-08:59`, `EPIC/M19:42`, `EPIC/M19:43`, `M19-01:53`, `M19-01:54`, `M03-10:62`

### D15: incident close signal and feedback capture
- **Question:** What counts as the agreement that an incident is resolved (REQ-ENG-091, REQ-WF-069), and are feedback votes captured by Slack buttons, by the `reaction_added` event, or both, and by whom?
- **Options:** (a) "closed" when a member clicks Resolve, the judge's resolve fires, or the channel is archived (whichever is first), plus the hang timeout; feedback by buttons first (reactions later), any channel member may vote, one vote per person per investigation; (b) reactions as the close signal; (c) an explicit owner-only close.
- **Recommended:** (a). Reason: buttons need no new manifest scope, and reactions are added later with D8. Reactions are not the close signal.
- **Waits:** M04-11, M07-10, M10-11, M10-13, M14-01.
- **Covers:** `EPIC/M10:71`, `M10-11:64`, `M14-01:55`, `EPIC/M10:72`, `M10-13:68`, `M10-13:69`, `M07-10:51`, `M04-11:79`

### D16: caps, budgets, judge button and shared-table ownership
- **Question:** Who owns the investigation budget (M02 or M12), what happens at a cap, is the judge button's press counted as human, and which epic creates each shared table?
- **Options:** (a) M02 builds the usage counter and check (query-limit layer); M12 adds cost and member limits on top; the first epic to need a shared table creates it, later epics extend it; running work is never stopped at a cap (REQ-GOV-217), the cap pauses only new starts and turns between work; the raw alert is still posted when a cap refuses; the judge cap stays as it is and is not migrated; a press counts as human; (b) M12 owns everything; (c) stop running work at a cap.
- **Recommended:** (a). Reason: REQ-GOV-217 says running work is never stopped at a limit. Keeping the counter in M02 lets M02-11 be a dependency-free counter. The judge cap stays because `make e2e-judges` depends on it.
- **Waits:** M02-11, M10-12, M12-04, M12-05, M12-06, M12-07, M12-08, M12-14, EPIC/M02, EPIC/M12.
- **Covers:** `EPIC/M02:74`, `M02-11:54`, `EPIC/M12:67`, `EPIC/M12:68`, `M12-14:58`, `M10-12:50`, `M12-07:55`, `M12-06:63`, `M12-04:64`, `M12-05:66`, `M12-08:60`

### D17: eval gate, human records and model selection
- **Question:** Where do eval runs happen given CI has no model credentials, what are the numeric limits, who owns the human incident records and expert review, and is there one model for every turn or a per-turn setting (and which judge model)?
- **Options:** (a) runs on a developer machine, results committed under `evals/results/`, and a CI check that the committed results match the code hash; limits in `thresholds.yaml` with proposed starting values; a better model means higher score first, then lower cost; one `AGENT_MODEL` default with a per-turn override table, and the judge uses a different model from the investigator where the subscription allows; (b) self-hosted runner with a key (needs D2 first); (c) no gate.
- **Recommended:** (a). Reason: it needs no new credentials and makes the gate recorded even if not enforced. Owner sign-off on the starting limits. Expert reviewers and their SLA cannot be defaulted.
- **Waits:** M13-02, M13-03, M13-04, EPIC/M13.
- **Owner sign-off:** yes. Named domain experts, the review SLA, and who owns the human incident records are OWNER decisions (see `EPIC/M13:48`, `M13-02:51`).
- **Covers:** `EPIC/M13:46`, `EPIC/M13:47`, `EPIC/M13:48`, `M13-02:50`, `M13-02:51`, `M13-03:57`, `M13-03:58`, `M13-04:59`, `M13-04:60`, `M13-04:61`

### D18: fail-safe defaults for empty allow lists and unknown write outcomes
- **Question:** An empty egress or index allow list: allow all (REQ-INT-016) or deny all (REQ-INT-039)? And after a write times out or the connection is refused, may the same action be retried?
- **Options:** (a) empty list means deny, with an explicit "allow all" flag for the spec's behaviour; an unknown write outcome blocks retry of that action, a new proposal needs a person to confirm state first; a refused connection counts as failed (not sent); (b) allow all when empty; (c) retry unknown writes.
- **Recommended:** (a). Reason: deny is the safe default when the spec conflicts with itself, and an unknown write may have been applied (orders-sync may have applied it).
- **Waits:** M03-08, M09-07, M12-01, M17-07.
- **Covers:** `M03-08:66`, `M12-01:65`, `M12-01:66`, `EPIC/M17:57`, `M17-07:53`, `M09-07:50`

### D19: credentials, secret store, key-encryption key and GitHub auth
- **Question:** Which secret manager (REQ-KNW-186): the M02 encrypted store, AWS Secrets Manager, or Vault? Where does the key-encryption key come from for the first release? Do the Slack and Claude tokens move into `secrets`? Is GitHub auth a GitHub App per customer or a token per connection, and is the GitHub write token valid for 8 hours per token or per session?
- **Options:** (a) M02 encrypted store; KEK from a file (`CINIPAL_KEK_FILE`) in the deploy environment with a KMS adapter behind the same interface; one versioned DEK per org (`org_keys`) via maintained envelope-encryption primitives shared by M02-02 and M17-01 (see D25); bot tokens stay in `.env`; GitHub uses a fine-grained token per connection with the same effective-permission checks, and the write token lasts 8 hours per token, not refreshed; (b) AWS Secrets Manager now; (c) GitHub App now.
- **Recommended:** (a). Reason: it needs no new cloud dependency and no customer-side app. Owner signed off on 2026-12-25.
- **Waits:** M02-02, M03-15, M09-01, M09-04, M14-02, M17-01, EPIC/M09, EPIC/M14.
- **Covers:** `EPIC/M09:69`, `M09-01:79`, `M17-01:57`, `M02-02:59`, `EPIC/M14:39`, `M14-02:57`, `M09-04:83`, `M03-15:60`

### D20: dedupe and repeat rules
- **Question:** When the same alert fires again, or a second `/rca` is posted in the same alert thread, is the investigation skipped, verified, or re-run? What is "repeat" when the same alert fires for a different cause?
- **Options:** (a) skip a repeat (same alert rule, same runbook, same fingerprint) within the dedupe window (30 min) and return the running investigation for a second `/rca` in that thread; a repeat requires the matched runbook's fix to still apply, otherwise investigate; (b) always re-investigate; (c) short verify turn on every repeat.
- **Recommended:** (a). Reason: the spec says "instead of investigating again", and the 30-minute window is the plan's proposal.
- **Waits:** M08-07, M11-07, M13-05.
- **Covers:** `M13-05:64`, `M13-05:65`, `M11-07:47`, `M08-07:64`

### D21: legacy demo state at cut-over
- **Question:** After cut-over, is `events.jsonl` kept as a read-only archive or imported once and deleted? Is `runbook-drafts.json` imported? Is the unredacted history scrubbed or dropped? Does `kb/` stay in git as the seed?
- **Options:** (a) import once with redaction and verify counts, then move the raw file out of the app's data directory (not left readable by the app); import `runbook-drafts.json` once, keeping open drafts; `kb/` stays in git as the seed only; (b) keep the raw file in the app's data directory; (c) discard history.
- **Recommended:** (a). Reason: the raw file holds unredacted results and parameters (M06-02), so it must not stay readable by the app.
- **Waits:** M01-01, M06-02, M10-01.
- **Covers:** `EPIC/M01:53`, `M06-02:64`, `M10-01:67`, `M10-01:68`

### D22: demo and test seed data
- **Question:** How are the demo connection, the first approver, the e2e users and `DEMO_WRITES_ENABLED` seeded, given that `e2e/` is locked and must not change?
- **Options:** (a) seed from environment variables and a non-locked config file; `DEMO_WRITES_ENABLED` on only when `E2E_TEST_HOOKS` or the demo profile is set; the first approver comes from an env var set by `make up`; the orders-sync connection is seeded write-enabled in demo mode only; (b) seed writes in every build; (c) seed through the locked scripts.
- **Recommended:** (a). Reason: production builds never carry demo write access, and nothing in `e2e/` needs to change.
- **Waits:** M02-06, M02-09, M12-02, EPIC/M02.
- **Covers:** `EPIC/M02:75`, `M02-06:61`, `M02-09:56`, `M12-02:60`

### D25: build-vs-buy library choices and envelope-encryption key model
- **Question:** Which maintained free/OSS libraries replace hand-built plumbing across the plan, and how is the key-model conflict between `M02-02` (key per secret) and `M17-01` (key per org) settled?
- **Decided (owner approved 2026-12-25):**
  1. **Durable workflows, queue and scheduler (`M01-02`, `M01-04`, `M15-05`):** **DBOS Python** (MIT) over Procrastinate, running on the same Postgres instance so D4 still holds. Covers durable steps (`M01-02`), background tasks and crash recovery (`M01-04`), and schedules (`M15-05`). Cinipal keeps its own evidence ledger and the never-redispatch-an-unknown-write rule (D18) on top. If `M01-02` is already built locally from the earlier hand-rolled spec, moving onto DBOS must happen before `M01-04` starts.
  2. **MCP protocol plumbing (`M02-05`, `M02-12`, `M02-14`, `M09-08`, `M11-11`):** Standardize on the **official Python MCP SDK (`mcp`)** everywhere (matching `M11-09`) with one shared outbound client (`tools/mcp_client.py`). Keep write classification, secret injection, and evidence recording in Cinipal.
  3. **PII detection (`M06-02`):** **Microsoft Presidio** (`presidio-analyzer` / `presidio-anonymizer`) with custom recognizers. Keep deterministic header/secret stripping, field allow-list, and fail-closed writes in Cinipal.
  4. **Vendor SDKs, mocks and query guardrails (`M09`, `M09-15`, `M02-07`):** Official SDKs (`boto3`, `kubernetes`, `datadog-api-client`, `elasticsearch`, `PyGithub`) instead of custom HTTP/auth/pagination; **Prism** or **WireMock** from pinned OpenAPI specs instead of custom FastAPI vendor mocks in `M09-15`; typed query shapes or upstream parsers instead of hand-parsed PromQL/LogQL in `M02-07`.
  5. **OIDC / OAuth2 (`M04-01`):** **Authlib** for OIDC/OAuth2 protocol mechanics (PKCE, state/nonce, code exchange, refresh) in `M04-01`. Leave `M04-04`'s already-landed hand-rolled MCP OAuth entry on `main` as-is. Keep Postgres sessions, revocation, Slack linking, and the two roles in Cinipal.
  6. **Eval runner (`M13-03`, `M13-04`):** **Promptfoo** with a custom provider for the repeat-run and model-comparison matrix. Keep Cinipal's causal-chain scorer, offline code-hash gate, and the Codex benchmark guard (D23/D24).
  7. **Envelope encryption and key model (`M02-02`, `M17-01`):** Maintained envelope-encryption primitives (`cryptography` AES-256-GCM + RFC 3394 `aes_key_wrap`, or `tink` `KmsEnvelopeAead`) using `CINIPAL_KEK_FILE` (per D19, KMS adapter behind the same interface). Settled on **one versioned DEK per org** (`org_keys`), shared by `M02-02` and `M17-01` via one crypto module, with `(org_id, purpose/table, record_id)` AAD and a fresh nonce per record. KEK rotation re-wraps `org_keys` in O(1); per-connection revocation zeroes `secrets.ciphertext` without affecting other connections.
- **Covers:** `M01-02`, `M01-04`, `M15-05`, `M02-02`, `M17-01`, `M02-05`, `M02-07`, `M02-12`, `M02-14`, `M04-01`, `M06-02`, `M09-04`, `M09-05`, `M09-07`, `M09-08`, `M09-09`, `M09-11`, `M09-15`, `M11-11`, `M13-03`, `M13-04`.

## Ticket-local questions

One line each: `ticket:line`, the question, then the default the ticket author can apply without the owner. No line is marked OWNER: each has a safe default, and the decisions that need owner sign-off are listed above. The 122 entries here plus the 149 cross-cutting references above equal 271.

- `M01-01:73` Postgres version, and may the root `.env` hold the DB password? **Default:** pin Postgres 16; allow the DB password in `.env` for this single install.
- `M01-03:53` Retry a model call after a timeout, not just a rate limit? **Default:** yes, once with backoff, for model calls only. Tool writes are never retried.
- `M01-04:55` A `running` task whose worker died: retry or fail? **Default:** resume from the last `done` step only when the next step is read-only; a step that may have written is marked `failed` and shown to the owner.
- `M02-03:66` Are `unverified` and `unhealthy` connections offered as tools? **Default:** no, as proposed.
- `M02-07:54` `TOOLS_MAX_RANGE` default. **Default:** 24 h, as proposed. The Loki dispute concerns ask spacing, not this limit.
- `M02-08:58` Move the permission-resolution file into M03 when M03 starts? **Default:** yes, at M03 start, keeping the interface stable.
- `M02-13:53` Use name and description heuristics for MCP tool classification? **Default:** yes, as a downgrade only (a write verb means write; never lowers a write).
- `M02-14:54` Is 300 s the right MCP tool timeout inside a 300 s turn? **Default:** keep 300 s; the turn limit is the outer bound.
- `M02-15:54` Move the service-account keys ticket to M11? **Default:** keep it in M02, as the owner already decided.
- `EPIC/M03:65` Do the six existing fix actions keep "Needs approval" on upgrade? **Default:** yes, so behaviour does not change.
- `M03-02:70` One row or two for org-level value and action policy of one tool? **Default:** one row (each fix action is one tool).
- `M03-03:75` When a permission becomes `blocked` with a pending request, remove buttons now or on click? **Default:** remove on the next card update and refuse the click.
- `M03-04:67` Who may set a connection to `read_write`? **Default:** Admin role only; until M04 exists, the connector owner via config.
- `M03-05:65` Is `risk_level` set by the agent or by a table? **Default:** a fixed table per tool in the M03-01 registry; the agent may raise it, never lower it.
- `M03-06:62` Mark Teams "partial" on the tracker when M03 closes? **Default:** yes, partial until M18.
- `M03-07:69` Can a dismissed request be re-proposed in the same incident? **Default:** yes, as a new request.
- `M04-01:92` Session lifetimes (30 min idle, 12 h absolute) are not in the spec. **Default:** use them as proposed and record them as an assumption.
- `M04-04:77` Rate-limit window: fixed or sliding? **Default:** sliding, as the ticket picks.
- `M04-04:78` Write `session_views` on first view only, or every view? **Default:** first view per session per user, to limit write volume.
- `M04-05:78` Groups: manual only, or synced? **Default:** manual groups created by an admin, no sync in M04.
- `M04-05:80` Service accounts are created in M04-03. **Default:** yes, as the ticket states.
- `M04-07:69` Per-action required rights (REQ-GOV-054) are not defined. **Default:** rights come from the M03-01 registry; writes need Admin, reads need Member.
- `M04-07:72` GitHub "run as approver" path (A1.7). **Default:** not built in M04; defer until the M09 write identity exists.
- `M04-08:81` May a team member who has left still see that team's knowledge? **Default:** no; access ends when membership ends.
- `M04-10:71` "Worker" investigations exist only from M15. **Default:** the list shows an empty set until then.
- `M04-12:69` Composer extraction: deterministic parser or model call? **Default:** a deterministic parser first.
- `M04-12:71` GEN-001 is cited but not in M4's 49 requirements. **Default:** exclude it; no change to M4 scope.
- `M04-14:67` Which Settings sections belong to M04? **Default:** the shell only in M04; the eight sections in later tickets.
- `EPIC/M04:77` Requirements from other epics (M19 items) sit in M04's list. **Default:** leave them where they are and mark the owning epic in the tracker; do not move tickets.
- `EPIC/M05:51` What does the `warn` action do? **Default:** record it and post to the alert channel; no investigation unless a filter says so.
- `EPIC/M05:52` Lifetime and rotation for the generic webhook token. **Default:** a per-connection token, rotated on demand, no automatic expiry.
- `M05-01:63` Store the raw alert payload? **Default:** store only after redaction.
- `M05-02:59` Does auto-join create a channel or only join one? **Default:** join only; creation left to Slack.
- `M05-03:59` Is a `/rca` mention in a channel with no matching pattern allowed? **Default:** allowed, with the alert named in the mention.
- `M05-04:61` Triage for filters with `auto_investigate = false`? **Default:** triage runs only in watched channels, as the ticket assumes.
- `M05-05:57` CloudWatch: EventBridge push or `DescribeAlarms` poll? **Default:** `DescribeAlarms` polling first (no AWS-side setup); EventBridge later.
- `M05-05:58` Sentry test project for the e2e step. **Default:** build the mapper with unit tests; defer only the e2e step until a test project exists.
- `M06-02:63` Which PII patterns are on by default? **Default:** email, card, SSN and phone all on; the admin can turn them off.
- `M07-01:65` Does a hypothesis carry its own confidence? **Default:** no; confidence stays at investigation level.
- `M07-03:61` Verification discards the only candidate: post it as unverified, or post "no verified root cause"? **Default:** "no verified root cause", as the spec says.
- `M07-04:58` Add causal-chain scoring (ENG-069, 0.8) now? **Default:** no; it belongs to the M13 eval harness.
- `M07-05:61` Build `source_url` in the connector or in the viewer? **Default:** the connector.
- `M07-06:58` Does the confirm button unlock anything? **Default:** no; it records the human check only.
- `M07-07:59` Does the human-wait exclusion also cover the M07-06 confirm wait? **Default:** yes.
- `EPIC/M08:69` Verdict (VIS-027) and outcome (ENG-036): one field or two? **Default:** two fields; the verdict is for the channel, the outcome for routing.
- `EPIC/M08:70` Which paging tool first? **Default:** PagerDuty, behind the adapter interface built in M08-08.
- `M08-02:68` Does a filter with no conditions match everything? **Default:** no, it matches nothing, to avoid accidental pages.
- `M08-03:71` Does a pattern without `*` or `?` match exactly or as a prefix? **Default:** exact.
- `M08-04:70` Should Adaptive learn from engagement? **Default:** no learning; only the default setting.
- `M08-05:70` Does a `silence` triage still post a message? **Default:** yes, one line in the alert thread, so silenced alerts stay visible.
- `M08-09:74` Write `none` at timeout or leave it absent? **Default:** write `none` at timeout, so every paged alert has one row (WF-008).
- `M08-11:59` "Applies to the next page": next page fired after the save, or next decided? **Default:** firing time, as the plan states; flagged in the ticket.
- `M08-12:61` Does "would make things worse" also cover closing an alert? **Default:** no; fix proposals only (GOV-266).
- `EPIC/M09:64` Kubernetes "restart, scale, undo" is a write, but M09 is read-only. **Default:** read-only in M09; write verbs move to a later epic.
- `EPIC/M09:67` Owner of the `disableWrites` flag (REQ-INT-053). **Default:** M09-01 adds `disable_writes` with default true.
- `M09-01:81` Same `disableWrites` question at the ticket level. **Default:** as above.
- `M09-02:69` Split REQ-KNW-007 (Datadog, New Relic)? **Default:** Grafana, Loki and Mimir now; Datadog and New Relic later.
- `M09-03:82` Default recurring interval per source. **Default:** 15 min for `github`, 1 h for `local_seed`.
- `M09-03:83` Source's connection disconnected: pause or keep the copy? **Default:** pause the source and keep the last copy.
- `M09-04:84` Snippet cap. **Default:** `snippet_max_lines` = 40, as proposed.
- `M09-05:61` Confirm the ten Datadog scopes. **Default:** use the list in the reference schema (`docs/product/spec/01-integrations.md`).
- `M09-06:50` Can Sentry's scope list be checked (token-scope endpoint)? **Default:** use the endpoint Sentry exposes; confirm against its API before the check is written.
- `M09-06:51` Is a DSN needed? **Default:** no; the connector never holds a DSN.
- `M09-08:56` Is "confirm read-only" enough with `readOnlyHint` alone? **Default:** both are required: the hint and an admin confirmation.
- `M09-09:67` Which identity mints the TokenRequest token? **Default:** a separate setup-only identity with `create` on `serviceaccounts/token` for the named target ServiceAccount only, never the reader role.
- `M09-09:68` The epic's "restart, scale, undo" is write, but this ticket is read-only. **Default:** read-only; write verbs deferred.
- `M09-09:69` Cluster-scoped reads (nodes, namespaces)? **Default:** allowed; RBAC limits them.
- `M09-10:58` Is `kubectl logs` a read operation? **Default:** yes, without `-f`, with a required `--tail` or `--since`.
- `M09-10:59` Should there be a command tool or typed tools only? **Default:** typed tools only; refuse every non-typed command.
- `M09-11:60` `sts:ExternalId` value: `traversal:<org id>` or other? **Default:** `cinipal:<org id>`.
- `M09-11:62` The four managed policies are for the reference product. **Default:** define our own least-privilege read-only policy set.
- `M09-12:50` Prefix entries in the CloudWatch allow list. **Default:** exact, or a trailing `*` only.
- `M09-13:59` Who owns the verb-list YAML? **Default:** product proposes, security reviews before first release.
- `M10-02:61` Where are alert links set? **Default:** front matter in `kb/` (the seed), as the plan says.
- `M10-02:62` Rename alerts in the demo `kb/`? **Default:** keep the text and add the key.
- `M10-03:69` Runbook draft: separate kind or `doc_edit`? **Default:** keep `runbook_draft`.
- `M10-04:73` Keep a rejected memory? **Default:** keep it for audit, excluded from retrieval.
- `M10-05:65` Guidance limit of 10,000 characters: hard cap or advisory? **Default:** hard cap at save, with a message; this keeps prompts bounded. The same question is `EPIC/M10:73`.
- `M10-05:66` Phrase list for the guard. **Default:** proposal review (M10-03) is enough; no model check.
- `M10-07:68` Do chats (`ask`) get the discovery list? **Default:** yes, names and descriptions only, within the prompt budget.
- `M10-09:67` Generalised skill: new skill or new version? **Default:** a new proposal on the same skill, which keeps history.
- `M10-10:66` Minimum record for a postmortem with no channel record. **Default:** at least a channel record or a description.
- `M10-11:65` Post the postmortem in the channel or the thread? **Default:** in the thread of the incident message; the channel if there is no thread.
- `M10-14:58` Offer Reinvestigate on chat answers? **Default:** alerts only, as the ticket says.
- `M10-15:59` Skip the setup checklist with a recorded reason? **Default:** no skip.
- `M10-15:60` Does "indexing" mean the M10-02 knowledge index? **Default:** yes.
- `M10-16:58` Knowledge Bank: top-level page or Settings? **Default:** a Settings section, which is reversible.
- `EPIC/M10:73` Guidance limit hard or advisory (same as M10-05:65). **Default:** hard cap.
- `M11-02:55` Scope service-account keys to routes or only surfaces? **Default:** surfaces only (`rest`, `knowledge`, `mcp`), as the ticket builds.
- `M11-04:59` Do the 300 s turn limit and the one-hour session limit both apply? **Default:** yes; a session may run several turns within one hour.
- `M11-04:60` `thinking_mode` values (REQ-API-018). **Default:** accept and store the values; depth behaviour is M13.
- `M11-06:66` Link target before the web app exists. **Default:** the Grafana dashboard link until M04 ships.
- `M11-08:50` Proactive findings per incident. **Default:** cap of 3, configurable.
- `M11-10:59` Depth modes (`triage`, `deep`, `auto`). **Default:** map only `lightning` and `default` to model config; the rest are M13.
- `M11-12:44` Tool description over 500 characters. **Default:** reject the tool (fail closed).
- `M11-12:45` The MCP "Blocked" list and the M03 "Blocked" state. **Default:** one model.
- `EPIC/M12:69` Fail-open read timeout (500 ms) and default org timezone (UTC). **Default:** as proposed.
- `M12-04:63` Is an @mention in an incident channel metered? **Default:** no; it is a follow-up (REQ-VIS-096), not a new billable chat.
- `M12-06:62` Read timeout before fail-open. **Default:** 500 ms, as proposed.
- `M12-08:61` Warning and critical thresholds. **Default:** 80% and 100%, as proposed.
- `M12-09:55` Hour budgets: rolling or fixed clock hours? **Default:** rolling.
- `M12-09:56` Do Slack follow-ups count toward the 15 concurrent sessions? **Default:** yes, as the spec says follow-ups count.
- `M12-10:53` "Top investigators": starter or approver? **Default:** the starter.
- `M12-10:54` Alert-triggered investigations: sessions, users, or both? **Default:** sessions, not users (they have no person).
- `M12-11:52` Who sets the credit rate and allowance? **Default:** settings; the values stay empty until an admin sets them.
- `M13-01:52` Legal review before the Trust page publishes the data-use statement? **Default:** yes; hold publication until reviewed.
- `M13-06:50` Does M10 already build the postmortem turn? **Default:** add the template and the two sections to M10's turn; no second turn.
- `M13-06:51` Suggested alerts: text or Grafana rule YAML export? **Default:** text.
- `EPIC/M14:37` Priority of the two slice requirements (P2 in the gap map, P1 in the spec). **Default:** P1, the requirement priority.
- `EPIC/M14:38` Split REQ-ENG-157 in the spec so M14-02 can be split? **Default:** keep one ticket and flag its size as L; do not edit the spec.
- `M14-02:58` Ingest only merged PRs and commits, or also deployments? **Default:** merged PRs and commits only.
- `M14-02:59` Which repository is the live test target? **Default:** no live GitHub test until the owner names a test repository; use recorded fixtures for unit tests.
- `EPIC/M15:52` Is the admin check built now as a function or after M05? **Default:** write the function now; wire it to triggers after M05.
- `M15-04:58` Block on M07, or ship the flat scratchpad first? **Default:** ship flat; upgrade with M07.
- `M15-05:58` May a non-creator edit a Worker's schedule? **Default:** no; admins only.
- `M15-05:59` May a schedule's turn open an investigation? **Default:** no; schedules post results only.
- `M17-02:53` Which proxy: Caddy or nginx? **Default:** Caddy (automatic certificates).
- `M17-05:57` Does "pipes" in REQ-INT-033 mean turns and requests? **Default:** yes.
- `M17-06:50` Can Loki and Prometheus take TLS listeners? **Default:** spike first; add a sidecar if they cannot.
- `M17-10:58` Standby period: product or operator setting? **Default:** operator setting.
- `M17-11:54` Does the injection corpus need a real model run? **Default:** a fake model; a nightly live run is a separate decision.
- `EPIC/M18:39` Elasticsearch in M18 or moved to M09? **Default:** keep it in M18, as listed, with no re-plan.
