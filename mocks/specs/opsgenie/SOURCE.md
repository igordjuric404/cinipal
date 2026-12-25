# Opsgenie Alert API v2 Spec Pin

- **Source URL:** https://docs.opsgenie.com/docs/alert-api
- **API Version:** `2.0.0`
- **Pinned Date:** `2026-12-25`
- **Auth:** `Authorization: GenieKey <key>` (default test key: `og_mock_cinipal_key`)
- **Guessed / silent behaviour:**
  - Acknowledge and close actions return HTTP `202` and apply immediately in memory (production Opsgenie processes them asynchronously via `requestId`).
  - `identifier` matches either `id` or `alias` regardless of `identifierType` query param.
