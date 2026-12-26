---
id: M03-10
title: Admin permission controls
epic: M03
priority: P0
status: done
size: M
depends_on: [M03-01, M03-02, M03-03, M04-01]
reqs: [REQ-WEB-052, REQ-SLK-017, REQ-ADM-020, REQ-VIS-164, REQ-GOV-020]
---

## Goal

Let an admin see and change each tool's permission (Blocked, Needs approval, Always allow) with the org default and task override visible, and let an admin block any built-in read tool. Setting Always allow needs an extra confirmation and starts only after review. Slack only uses write tools that an admin has switched on.

## Current state

- No permission UI. The only "setting" is the fixed table in `connector/app/messages.py:19`.
- Built-in reads are a CLI allowlist in `agent/bin/cinipal-agent:144`. No block switch.
- Slack: every fix button needs an Approve click (`flow.py` `on_click`); there are no switches.
- No roles or admins (M04 supplies Admin and Member).

## Scope

- Web app pages (M04): tool list with the three values, the org default and task override (greyed-out options show a hover explanation of why they are unavailable, for example "Needs an admin role" or "Set at organization level first").
- Admin API routes (M11 owns the REST surface; this ticket defines the handlers): `GET /api/v1/tools`, `PUT /api/v1/tools/{id}/permission`.
- Extra confirmation (ADM-020): setting `always_allow` requires typing the tool name and a reason; writes `set_by`, `reason`, `set_at`.
- Review gate (VIS-164): a write action's `always_allow` value is accepted only after its record has been reviewed. Add `reviewed_by` and `reviewed_at`; `always_allow` without them is refused.
- Read tools (GOV-020): an admin can set any built-in read tool to `blocked`. The agent's allowlist (`agent/bin/cinipal-agent`) reads the registry value at turn start and omits blocked read commands. Blocked reads produce no events (GOV-005).
- Slack: `/cinipal tools` shows only write tools that are enabled for the org (SLK-017). Admin change is made in the web app; Slack shows the state read-only.

## Acceptance criteria

- [ ] The tool list shows each tool's value, org default and task override; each greyed-out option has a hover explanation (WEB-052).
- [ ] Slack lists and uses only write tools that an admin has switched on (SLK-017). A disabled tool gets no button.
- [ ] Setting `always_allow` requires the extra confirmation and a reason; without them the change is refused (ADM-020).
- [ ] `always_allow` on a write action needs `reviewed_by` and `reviewed_at` set first; the start value for a new write action is `needs_approval` (VIS-164).
- [ ] An admin can set any built-in read tool to `blocked`; the next agent turn does not get that command (GOV-020). A test checks the allowlist built from the registry.
- [ ] A non-admin cannot change a permission (depends on M04 roles).
- [ ] Each change is an audit event (M03-09 and M06).

## Tests

- Unit, `tests/test_admin_permissions.py` (new): confirmation required, review gate, read-tool blocking, allowlist generation, non-admin refused (with a stub role check until M04).
- Unit: `tests/test_slack_tools.py` (new): the Slack tool list shows only enabled write tools.
- Live: the locked `agent` e2e tests use the allowlist; after any change to `agent/bin/cinipal-agent`, run `make e2e-agent` in a test environment (this is a read-only check; no Slack write needed).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WEB-052 | Resolve shall show the tool permission for each tool as Blocked, Needs approval or Always allow, with organization default, team override and Task override, and shall explain greyed-out options on hover. | R |
| REQ-SLK-017 | Resolve shall use only write tools that are switched on, with the permissions the admin set, in Slack. | R |
| REQ-ADM-020 | Traversal shall require an extra confirmation when an admin sets an action to Always allow. | T |
| REQ-VIS-164 | Each action shall start at Needs approval and move to Always allow only after its record is reviewed. | R |
| REQ-GOV-020 | Built-in read tools shall default to Always allow, and an admin shall be able to block any one of them. | R |

## Notes

- Depends on M04 for roles and the web app. Until M04 exists, the admin checks are stubs and the API routes are not exposed.
- Cross-epic: REST routes are M11; roles are M04.
- Team level excluded (no enterprise features).
- Risk: making the agent's read allowlist dynamic changes `agent/bin/cinipal-agent`, which is the agent's security boundary. Keep the deny rules; only the allow list changes.
- Soft link: M04-02 (role check for permission changes); until then the deploy-time admin token gates changes, as in M03-13, and no other user can change a permission.
