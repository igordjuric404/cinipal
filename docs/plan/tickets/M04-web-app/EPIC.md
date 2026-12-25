---
id: M04
title: Web app shell, sign-in, roles
phase: 1
priority: P0
status: todo
depends_on: [M01]
---

# M04 Web app shell, sign-in, roles

## Goal

Give Cinipal a browser surface: a FastAPI + React app with local and OIDC sign-in, the Admin and Member roles
bearer-token API keys, and the first web pages: Investigations
list and run view, Actions, Integrations and Settings. Slack stays as it is, but its actors are checked against
the same users and roles.

## Why

Gap areas (see `docs/product/gap-blueprint.md` section 2, items 4 and 3, and the area epics this epic covers):

- Blueprint gap 4, "No web app, no users": both products' main surface is missing. Area epics GOV E4, DEP E3,
  UI E1, UI E6, INT E11, VIS E2 (`docs/product/gaps/07-governance-identity-gaps.md` E4, `06-interfaces-apis-gaps.md`
  E1 and E6, `02-deployment-data-security-gaps.md` E3, `01-integrations-gaps.md` E11, `08-visibility-commercial-gaps.md` E2).
- Today every port binds `127.0.0.1` with no auth (CLAUDE.md Architecture). `/events` and `/admin/audit` are open.
  The fix endpoint only checks that the two headers exist (`demo/app/faults.py`, around line 588).
- Any non-bot Slack user can click Approve (`connector/app/flow.py` `on_click`, `connector/app/runbook.py` `human`).
- Blueprint rule 4: every row has `org_id`, and every state the Slack buttons need lives in Postgres. This epic
  depends on the M1 store for both.

## Child tickets

| Id | Title | Priority | Size | Depends on | Reqs | Build order |
|---|---|---|---|---|---|---|
| M04-01 | Web app shell and browser sign-in (OIDC PKCE, secure cookies, CSRF) | P0 | M | [M01-01] | 3 | 1 |
| M04-02 | Organizations, users, roles and local sign-in | P1 | M | [M01-01, M04-01] | 2 | 2 |
| M04-03 | API keys and Bearer authentication | P0 | M | [M01-01, M04-02] | 6 | 3 |
| M04-04 | Sessions API scoping, token rate limit and MCP OAuth entry | P1 | M | M04-01, M04-03 | 5 | 4 |
| M04-05 | Connection access model (Open or Restricted) (`dropped`) | P1 | M | [M02-09, M04-02] | 0 | 5 |
| M04-06 | Slack actor identity and inbound checks | P1 | M | [M01-01, M04-02] | 2 | 6 |
| M04-07 | Approval authority | P1 | S | [M03-03, M04-02, M04-06] | 2 | 7 |
| M04-08 | Knowledge roles and org-wide sources | P1 | M | [M04-02, M02-03] | 2 | 8 |
| M04-09 | Knowledge endpoint gating and retention statement | P1 | M | [M04-08, M06-02, M01-02] | 5 | 9 |
| M04-10 | Investigations list, tabs and visibility | P1 | M | [M01-01, M04-02] | 3 | 10 |
| M04-11 | Investigation run view | P1 | M | [M04-10, M02-05] | 2 | 11 |
| M04-12 | Investigation start paths: composer and Deep Investigation | P1 | S | [M04-11, M07-09] | 2 | 12 |
| M04-13 | Actions page (Policies and Activity, admin only) | P1 | M | [M03-10, M03-14, M06-02, M04-02] | 2 | 13 |
| M04-14 | Settings shell and personal usage view | P1 | S | [M02-03, M04-02, M04-03] | 2 | 14 |
| M04-15 | Admin integration setup UI | P1 | M | [M04-14, M02-10, M09-02] | 0 | 15 |

Total: 13 live child tickets and 1 dropped (M04-05), 38 requirements (4 P0, 34 P1), each in exactly one child.

## Exit criteria

- [ ] Browser sign-in works with local and OIDC providers; PKCE, short-lived tokens, HTTPS-only strict same-site cookies and CSRF checks are tested (M04-01, M04-02).
- [ ] Organizations, users and the Admin and Member roles exist as Postgres rows with `org_id`; the role matrix is enforced in one place (M04-02).
- [ ] Every REST call needs a Bearer token; personal and MCP keys work; revocation is immediate; 401 and 403 carry the specified headers and codes (M04-03).
- [ ] Each token is limited to 120 requests per minute with `429` and `Retry-After` (M04-04).
- [ ] Slack actor checks (M04-06) and approval authority (M04-07) gate who may approve, follow up or start investigations; bots never approve (M04-06, M04-07).
- [ ] Knowledge endpoints and the knowledge bank require the Member role or higher; an Admin manages sources (M04-08, M04-09).
- [ ] Investigations list, run view, start paths, Actions page and Settings render from the web app and respect roles (M04-10 to M04-14).
- [ ] No unauthenticated write path remains: `/events`, `/admin/audit` and the Slack test hook are behind auth or the test-only gate (M04-03, M04-06).
- [ ] `make test` and `make lint` pass; the locked e2e suite (`e2e/LOCK.sha256`) still verifies and passes.

## Out of scope

- P2 and P3 requirements of these area epics: SAML/SCIM and IdP group sync (M19), magic-link sign-in and invite codes beyond the basics (GOV E4 items later in the gap map),
  Microsoft Teams auth (M18), the MCP server tools themselves (M11), the investigation view v2 (M7), metering (M12).
- The Slack and Teams signature model for Socket Mode vs HTTP events beyond what M04-06 needs.
- Enterprise features (owner decision 2026-12-15): connection access lists (M04-05, dropped), team knowledge roles and team sources, the Read-only and Setup-only roles, service-account keys and approvals, and team-level Slack rules. Not built.

## Risks and open questions

- Decision D10 ([DECISIONS.md](../../DECISIONS.md)), owner 2026-12-15: two roles (Admin, Member). Read-only and Setup-only are not built.
- Question: Several requirements belong to other master epics but sit in this epic's list: M19 (per-connection **Default (applies unless the owner objects):** leave them where they are and mark the owning epic in the tracker; do not move tickets.
  access, teams), M11 (REST, MCP, Slack v2 surfaces), M3 (approver rules), M10 (knowledge endpoints), M20 (retention).
  Each child ticket says which parts it builds here and which it leaves to the owner epic. Confirm the split.
- Epic-level dependency: M04-14 needs usage data from M12, but M12 depends on M4. M04-14 builds the view on M02 and
  reads a stub until M12 lands.
- The web app package layout (FastAPI backend and React + Vite frontend, blueprint decision 3) is set by M04-01 and
  is reused by M11 and M12.
- Session and token lifetimes are not stated in the spec (`docs/product/spec/07-governance-identity.md` line 680).
  M04-01 proposes values and asks for sign-off.
