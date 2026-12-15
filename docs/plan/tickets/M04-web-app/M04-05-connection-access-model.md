---
id: M04-05
title: Connection access model (Open or Restricted)
epic: M04
priority: P1
status: dropped
size: M
depends_on: [M02-09, M04-02]
reqs: []
---

## Goal

Add per-connection access: a connection is Open to everyone in the org by default, or Restricted to selected users,
groups and service accounts (at least one). Only org admins change that list. An investigation runs only with the
connections the initiating user is allowed to use, so the agent never sees a connection the user could not use.

## Current state

- Config is global in `.env`; every connection is shared by all Slack users (`docs/product/gaps/01-integrations-gaps.md` E11).
- The agent gets all fixed sources. There is no per-user filter (`connector/app/agent.py` runs one turn with the whole
  KB and all sources; `agent/prompt-investigate.md` names the fixed sources).
- Connections themselves (config, credential store, health) come from M02 (Tool layer). This ticket adds the access
  list on top.

## Scope

- Postgres tables: `connections` is owned by M02; this ticket adds `connection_access` (`connection_id`, `org_id`,
  `principal_type` in `user` | `service_account` | `group`, `principal_id`, `granted_by`, `granted_at`) and a
  column `access_mode` in `open` | `restricted` on `connections`, default `open`.
- Create default: a new connection gets `access_mode = 'open'` with no rows in `connection_access`.
- Restricted save rule: `access_mode = 'restricted'` requires at least one `connection_access` row. Saving with zero
  rows is refused with 422. Removing the last row sets the mode back to open only through an explicit "make open" action.
- Admin-only writes: `PUT /api/v1/connections/{id}/access` checks `connections.manage` (Admin role, M04-02). Member and
  Read-only get 403. Setup-only is not built here.
- Effective access function `can_use(user, connection)`: open → true; restricted → true if the user has a direct
  grant or is in a granted group. Service accounts use the same rule.
- Investigation filter: the investigation start path (M07 agent turn) calls `visible_connections(user, org)` and
  passes only those connections to the agent's tool server (M02 MCP tool server). Connections the user cannot use are
  left out entirely, not listed as denied.
- Restricted badge for the Integrations page: list response includes `access_mode`; org admins also get the principal
  list, other users only see `Restricted`.

## Acceptance criteria

- [ ] A new connection is created with `access_mode = 'open'` and no access rows.
- [ ] `PUT` with `restricted` and an empty list returns 422 and changes nothing.
- [ ] Restricting to one user, then calling `can_use` for another user returns false; for the named user, true.
- [ ] A group grant gives access to its members and not to others.
- [ ] A Member or Read-only user calling `PUT .../access` gets 403; an Admin gets 200.
- [ ] Changing `access_mode` to open re-enables all users at once (next request).
- [ ] An investigation started by user A does not receive a restricted connection that A cannot use (asserted on the tool list the agent gets).
- [ ] The Integrations list shows `Restricted` to a non-admin and the principal list to an admin only.
- [ ] Every access row carries `org_id`; a grant in org A never applies in org B.

## Tests

- Unit tests in `tests/`: `can_use` truth table (open, restricted, user grant, group grant, service account grant),
  422 on empty restricted list, role checks, tool-list filter for an investigation. No network.
- Integration check in `control/tests/test_connection_access.py` (new folder) with two users and one restricted connection.
- No locked test change. The e2e agent turn is not altered; the fixed-source list is passed through the new filter only when the tool layer exists.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.
- Cross-epic: per-connection access is part of M19 (Enterprise identity: "per-connection access, service accounts").
  Built here because REQ-INT-278 to 282 are assigned to M4 and M07 and M07-approval (M04-07) needs it first. M19 adds
  group sync from IdP groups.
- Depends on M02 for the `connections` table. If M02 names the table differently, this ticket follows M02.
- Question: Groups: this ticket needs a `groups` table with no sync. Is a manual group (created by an admin, members **Default (applies unless the owner objects):** manual groups created by an admin, no sync in M04.
  picked by hand) enough for M4, with IdP group sync left to M19?
- Question: Service accounts (Traversal Workers, Traversal Chat) are not in M4 yet; M04-03 creates them. Confirm the **Default (applies unless the owner objects):** yes, as the ticket states.
  two built-in accounts are created at install.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-278 | A Traversal restricted connection shall be usable only by the selected users, groups and service accounts, and at least one must be selected. | T |
| REQ-INT-279 | A Traversal new connection shall default to Open access. | T |
| REQ-INT-280 | Only org admins shall change which users and service accounts may use a Traversal connection. | T |
| REQ-INT-282 | A Traversal investigation shall leave out any connection the initiating user cannot use. | T |
