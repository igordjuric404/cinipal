# Sentry REST API Spec Pin

- **Source URL:** https://raw.githubusercontent.com/getsentry/sentry/master/api-docs/openapi.json
- **API Version:** `0`
- **Pinned Date:** `2026-12-25`
- **Auth:** `Authorization: Bearer <token>` (default test token: `sntrys_mock_cinipal_token`)
- **Guessed / silent behaviour:**
  - Cursor pagination uses simple numeric `offset:limit:0` tokens in `Link` header (`results="true"` / `results="false"`).
  - Issue `count` is serialized as a string, matching Sentry's documented response shape.
