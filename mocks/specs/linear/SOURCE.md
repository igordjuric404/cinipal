# Linear GraphQL API Spec Pin

- **Source URL:** https://raw.githubusercontent.com/linear/linear/master/packages/sdk/src/schema.graphql
- **API Version:** GraphQL SDL (2026-12-25)
- **Pinned Date:** `2026-12-25`
- **Auth:** `Authorization: <key>` or `Authorization: Bearer <key>` (default test key: `lin_api_mock_cinipal`)
- **Guessed / silent behaviour:**
  - Mock GraphQL executor supports named/anonymous `query` and `mutation` operations for the fields declared in `schema.graphql` (`issues`, `issue`, `teams`, `issueCreate`, `commentCreate`), not arbitrary introspection or fragments.
  - Cursor values are opaque base64-free string offsets (`cursor:<index>`).
