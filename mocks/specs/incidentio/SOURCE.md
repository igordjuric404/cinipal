# incident.io REST API v2 Spec Pin

- **Source URL:** https://api.incident.io/v2/openapi.json
- **API Version:** `2.0.0`
- **Pinned Date:** `2026-12-25`
- **Auth:** `Authorization: Bearer <token>` (default test token: `inc_mock_cinipal_token`)
- **Guessed / silent behaviour:**
  - `idempotency_key` deduplicates repeated `POST /v2/incidents` calls in memory by returning the existing incident.
  - `page_size` and `after` query parameters paginate in deterministic creation order.
