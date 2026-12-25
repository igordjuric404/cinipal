# PagerDuty REST API v2 Spec Pin

- **Source URL:** https://raw.githubusercontent.com/PagerDuty/api-schema/main/reference/REST/openapiv3.json
- **API Version:** `2.0.0`
- **Pinned Date:** `2026-12-25`
- **Auth:** `Authorization: Token token=<key>` (default test key: `pd_mock_cinipal_key`)
- **Guessed / silent behaviour:**
  - `From` header is optional in the mock (PagerDuty requires it on some write endpoints when using account-level API keys).
  - Transitioning directly from `triggered` to `resolved` is permitted without an intermediate `acknowledged` state.
