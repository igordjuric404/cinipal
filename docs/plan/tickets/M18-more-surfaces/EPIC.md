---
id: M18
title: More surfaces and sources
phase: 3
priority: P1
status: todo
depends_on: [M09, M11]
---

## Goal

Add more surfaces (Microsoft Teams, and the ticketing and knowledge sources) and more data sources. This folder covers only the P0/P1 slice of master epic M18. Its two P1 requirements are both Elasticsearch connection rules, which the master-epic file places here but which belong to the M09 core-integrations build. The Teams, Jira, Linear, Notion, Confluence, ServiceNow, LaunchDarkly, SQL, PDF upload and generated-wiki work of M18 has no P0/P1 requirement in the current items and is not ticketed here.

## Why

Gap areas: `docs/product/gaps/01-integrations-gaps.md` (INT E12, ticketing and data stores), `docs/product/gaps/06-interfaces-apis-gaps.md` (UI E8, surfaces), `docs/product/gaps/05-knowledge-learning-gaps.md` (KNW E7, uploads and wiki). Blueprint: `docs/product/gap-blueprint.md` section 3 (M18 row, depends on M09 and M11).

## Child tickets

| Id | Title | Priority | Size | Depends on | Reqs | Build order |
|---|---|---|---|---|---|---|
| M18-01 | Elasticsearch Cloud connection keys (read-only, user key) | P1 | S | M02-03 | 2 | 1 |

Total: 1 child ticket, 2 requirements.

## Exit criteria

- [ ] Every REQ in the child table has its acceptance criteria met and its test passing in `make test`.
- [ ] An Elasticsearch Cloud connection cannot be saved with a cross-cluster key or with a key that has write privileges (M18-01).
- [ ] The locked e2e suite still passes; `e2e/`, `agent/fixtures/` and `deploy/sim/` are not edited.

## Out of scope

- Microsoft Teams adapter (UI E8), Jira, Linear, Notion and Confluence via MCP (INT E12), ServiceNow, LaunchDarkly, SQL sources, uploads with PDF and the generated wiki (KNW E7). These are P2/P3 or unrated in the current items and come later.
- The Elasticsearch and OpenSearch read tools themselves (M09).

## Risks and open questions

- Question: the two requirements are Elasticsearch-only, and M18's stated scope does not mention Elasticsearch. Confirm with the owner that they stay in M18 or move into M09. The ticket notes both options. **Default (applies unless the owner objects):** keep it in M18, as listed, with no re-plan.
- Cross-epic: M09 (Elastic/OpenSearch) must exist before M18-01 can be used end to end. The ticket builds the credential rules and their tests so M09 can use them.
