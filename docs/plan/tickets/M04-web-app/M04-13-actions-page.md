---
id: M04-13
title: Actions page (Policies and Activity tabs, admin only)
epic: M04
priority: P1
status: todo
size: M
depends_on: [M03-10, M03-14, M06-02, M04-02]
reqs: [REQ-WEB-019, REQ-VIS-042]
---

## Goal

Build the Actions page with a Policies tab and an Activity tab. Both are visible and editable only by org admins.
The Activity tab shows the action history, which only administrators can see. Today the fix list is hard-coded, so
the page reads from the policy store (M3) and the action history (M3, audited via M6).

## Current state

- No policy store or UI. The fix list is hard-coded in `connector/app/messages.py` `FIX_ACTIONS` (line 19), and
  `demo/app/faults.py` holds the demo fixes.
- Any non-bot Slack user can approve; the action history is not visible to anyone in the web app (`docs/product/gaps/08-visibility-commercial-gaps.md`).
- Policy rows and proposals come from M3 (Policy engine and approval lifecycle); audit events from M6.

## Scope

- Route `/actions` with two tabs, `Policies` and `Activity`. The route guard requires `actions.policy` (Admin only,
  M04-02). Member gets 403 from the API and no navigation entry.
- Policies tab: list of actions from the M3 action catalog with their current policy (Blocked, Needs approval, Always
  allow) and the required permissions (M04-07). Editing calls the M3 policy API; this ticket builds the screen and
  the admin check, not the policy rules.
- Activity tab: list of proposals and outcomes (pending, approved, denied, expired, failed, unknown per M3), filtered
  by action, connection and status. Each row shows the approver (`approved_by_user_id`) and never the raw arguments
  (redaction from M6 applied).
- `GET /api/v1/actions/activity` and `GET /api/v1/actions/policies` both use `actions.policy`; no other role can call them.
- The Slack approve buttons stay as they are until M3 replaces them; the Activity tab reads from the M3 proposal table.

## Acceptance criteria

- [ ] An Admin sees both tabs; a Member gets 403 on both endpoints and does not see the nav item.
- [ ] The Policies tab lists every action in the catalog and no hard-coded entry outside it (test compares to the catalog).
- [ ] The Activity tab lists proposals with their final status and approver; a denied row shows the denial reason from M04-07.
- [ ] No row or API response includes raw tool arguments or a secret (test greps the response for a planted secret value).
- [ ] Every query filters on `org_id`.

## Tests

- Unit tests in `tests/`: role check for both endpoints, redaction of Activity rows (planted secret), nav entry
  visibility by role, catalog-vs-screen list comparison. No network.
- Web component tests with a mocked API (`control/web/`).
- Integration test `control/tests/test_actions_page.py` (new folder).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WEB-019 | The Traversal Actions page shall have Policies and Activity tabs, visible and editable only by Org admins. | T |
| REQ-VIS-042 | The action history shall be visible to administrators only. | R |

## Notes

- Priority P1 for both. The policy rules, expiry and re-check are M3; this page is the admin surface over them.
- Cross-epic: the action history data model and audit events are M6 (Audit log and redaction) and M3 (action history).
  Dependency on M6 is listed; if M6 is later than M4, the Activity tab reads M3's proposal table only and M6 adds audit detail.
- Cross-epic: the Policies editor UI rules (what a policy means per tool) are M3. This ticket is the screen.
- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): Should Member see their own actions in Activity (not admin-only)? The spec says administrators only (REQ-VIS-042); this ticket follows the spec.
