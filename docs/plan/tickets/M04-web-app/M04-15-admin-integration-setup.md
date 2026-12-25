---
id: M04-15
title: Admin integration setup UI
epic: M04
priority: P1
status: todo
size: M
depends_on: [M04-14, M02-10, M09-02]
reqs: []
---

## Goal

Own the admin setup screen under Settings → Infrastructure (Connectors), starting with Grafana.

## Scope

- Let an org admin connect, test, rotate and revoke a Grafana connection and view its current health. Use the M02 connection and secret APIs and M02-10 test-query and health APIs. Reuse the screen for later vendor adapters.
- Show the outcome of connect, test and rotate without reading back saved credentials. Show failed, stale and revoked states without exposing tokens or query secrets. Keep connections read-only by default.

## Acceptance criteria

- [ ] An org admin connects the local Grafana instance, runs a read-only test and sees health. A failed connect or rotation shows a redacted error and leaves any existing working connection intact.
- [ ] A successful rotation uses the new credential; a revoked connection can no longer run a query and shows its revoked state.
- [ ] Non-admins cannot access the setup actions, including through direct API calls. Admins cannot access another org's connections. No saved credential is returned to the UI.
