# Datadog API v1/v2 Spec Pin

- **Source URL:** https://raw.githubusercontent.com/DataDog/datadog-api-client-python/master/.generator/schemas/v1/openapi.yaml
- **API Version:** `v1` / `v2`
- **Pinned Date:** `2026-12-25`
- **Auth:** `DD-API-KEY` and `DD-APPLICATION-KEY` headers (default test keys: `dd_mock_api_key` / `dd_mock_app_key`)
- **Guessed / silent behaviour:**
  - `POST /api/v2/logs/events/search` filters by substring match on `filter.query` against service/message rather than full Datadog log query syntax.
  - `meta.page.after` uses an integer offset encoded as a string cursor.
