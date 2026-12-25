---
id: M04-14
title: Settings shell and personal usage view
epic: M04
priority: P1
status: todo
size: S
depends_on: [M02-03, M04-02, M04-03]
reqs: [REQ-WEB-018, REQ-VIS-101]
---

## Goal

Build the Settings area as a shell with the sections the spec names (Personalization, Channel management, Actions,
Usage and limits, Account management, Infrastructure (Connectors), API keys, MCP), with each section's role rule,
and a usage view where a non-admin member sees only their own usage. The API keys and MCP sections are the screens
for M04-03 keys, including the MCP key create-and-show-once flow.

## Current state

- No settings UI. Configuration is `.env` only (CLAUDE.md Gotchas: `connector/compose.yml`, `standin/compose.yml`).
- Connectors are configured by hand in `.env` (M02 adds the connector config and health screens).
- No usage data. M12 (Metering) owns tokens, cost and usage limits.

## Scope

- Route `/settings` with left-hand sections: Personalization (user timezone and 24-hour time, as the spec's changelog
  notes), Channel management (links to incident channel settings, M11 owns the content), Actions (link to M04-13),
  Usage and limits (M12), Account management (sign-out, own profile), Infrastructure (Connectors, setup owned by M04-15),
  API keys (M04-03 screens: create personal key, show once, revoke), MCP (create MCP key, show once).
- Role per section: `Personalization` and `Account management` for every signed-in user; `Connectors` and
  `Channel management` for Admin; `API keys` for every user for own keys;
  `Actions` for Admin (M04-13); `Usage and limits` per the usage view below.
- Usage view: `GET /api/v1/usage/me` returns only the caller's own usage. Admin gets `GET /api/v1/usage` for the org (M12
  data). Members see their own usage only; the API never returns other members' rows to them.
- Until M12 exists, the usage view returns zeros with `source = "not_metered"` so the page stays honest.

## Acceptance criteria

- [ ] The Settings sections listed in the spec exist in the nav; Admin-only sections are hidden from Member users (test on the nav model).
- [ ] A Member's `GET /api/v1/usage/me` returns only that member's rows; `GET /api/v1/usage` returns 403 for them.
- [ ] An Admin's `GET /api/v1/usage` returns org rows and never another org's.
- [ ] The MCP key screen shows the plain key once; reloading the page does not show it again.
- [ ] Timezone and 24-hour preference save per user and are used by the web app's time formatter.
- [ ] `usage/me` returns `source = "not_metered"` and zeros until M12 is wired.

## Tests

- Unit tests in `tests/`: nav visibility per role, usage row filter (own vs org), show-once key flow state machine. No network.
- Web component tests with a mocked API for the Settings shell and the key screen.
- Integration test `control/tests/test_settings.py` (new folder).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WEB-018 | The Traversal Settings area shall contain Personalization, Channel management, Actions, Usage & limits, Account management, Infrastructure (Connectors), API keys and MCP. | T |
| REQ-VIS-101 | Non-admin members shall see only their own usage in the usage view. | T |

## Notes

- Priority P1 for both. A shell first: each section can be a placeholder until its owner epic lands, and the nav must
  still show the section.
- Cross-epic: usage numbers come from M12 (Metering, limits, analytics). M12 depends on M4, so this ticket depends only on
  M2 and M04-02 and reads a stub until M12 lands. This avoids an epic-level cycle.
- Channel management content is M11 (Slack v2). Leave the Connectors route as a placeholder until M04-15 supplies the setup UI.
- Question: The spec's Settings list has eight sections; the epic's "Settings" bullet is the shell only. Confirm that **Default (applies unless the owner objects):** the shell only in M04; the eight sections in later tickets.
  Channel management and Connectors can be placeholders in this shell ticket.
- Soft link: M02-11 (limits shown and edited under Usage); until then the Usage section shows the `not_metered` stub only.
