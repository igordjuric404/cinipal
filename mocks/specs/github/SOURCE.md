# GitHub REST API Spec Pin

- **Source URL:** https://raw.githubusercontent.com/github/rest-api-description/main/descriptions/api.github.com/api.github.com.json
- **API Version:** `2022-11-28`
- **Pinned Date:** `2026-12-25`
- **Auth:** `Authorization: Bearer <token>` or `Authorization: token <token>` (default test token: `ghp_mock_cinipal_token`)
- **Guessed / silent behaviour:**
  - `Link` pagination header format uses `<url?page=N&per_page=M>; rel="next"` with deterministic in-memory ordering.
  - Rate-limit `429` with `Retry-After: 60` is triggered on demand via `X-Mock-Rate-Limit: 1` (GitHub also uses `403` for primary rate limits and `429` for secondary rate limits).
