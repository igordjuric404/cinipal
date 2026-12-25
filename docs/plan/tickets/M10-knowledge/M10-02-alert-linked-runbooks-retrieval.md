---
id: M10-02
title: Alert-linked runbooks and relevance retrieval
epic: M10
priority: P1
status: done
size: M
depends_on: [M10-01]
reqs: [REQ-KNW-004, REQ-KNW-005, REQ-ENG-142]
---

## Goal

Bind a runbook to the alert rules it covers, so its full text goes into the investigation input whenever one of those alerts fires, and find every other runbook and doc by a relevance search that returns snippets, not whole files.

## Current state

- `kb/runbooks/stale-prices.md`, `db-pool.md`, `webhook-signing-key.md` name their alert in plain text (for example `Alert: StalePrices`). There is no link field.
- `agent/prompt-investigate.md` step 1 asks the agent to read `services/` first, then `runbooks/` and `incidents/` that match. The agent does this with Glob, Grep and Read over `/kb`.
- `connector/app/kb.py` `_read()` (about line 171) caps each read at 20,000 characters. Nothing ranks results.
- `connector/app/kb.py` `front_matter()` (about line 156) and `resolve_runbook()` (about line 215) read the `runbook:` key of incident notes only.
- `connector/app/flow.py` `run_incident()` (about line 188) builds the investigate input from the alert. It does not pass runbook text.

## Scope

- Link table `knowledge_alert_links(org_id uuid not null, alert_rule text not null, document_id uuid not null references knowledge_documents(id), primary key (org_id, alert_rule))` (M10-01 store).
- Source of the link: a front matter key `alerts: [StalePrices]` in each `kb/runbooks/*.md` file, read at seed time into the table. The web UI to set links is M04. QUESTION below.
- `flow.run_incident()` looks up the alert name in the link table and passes the full text of the linked runbook in the investigate input (`make_input`), so REQ-KNW-004 does not depend on the model reading `/kb`.
- Full-text index on `knowledge_documents` (`tsvector` over title, path and a one-line summary) with a GIN index. The search helper `cinipal-knowledge search '<query>' [--limit 5]` runs next to `cinipal-logs` and `cinipal-metrics` in the agent image. It returns path, title and a snippet, never the full text.
- The investigate prompt step 1 is changed so the agent searches first and reads only the files the search returns.
- Keep the existing 20,000 character read cap as a per-file ceiling.

## Acceptance criteria

- [ ] A runbook with `alerts: [StalePrices]` is stored with a link; when `StalePrices` fires, its full text is in the investigate input (asserted in a unit test with a fake alert).
- [ ] An alert with no link passes no runbook text; the agent still gets the search helper.
- [ ] `cinipal-knowledge search` returns at most `--limit` results, each with path, title and snippet, and no full text.
- [ ] A linked runbook is used in full even when a search would not rank it first.
- [ ] Changing the front matter of a runbook and re-seeding updates the link; removing it removes the link.

## Tests

- Unit (`tests/test_kb.py`, `tests/test_knowledge_retrieval.py`, new): front matter parsing of `alerts:`, link upsert on seed, `run_incident` input contains the linked text, search ranking by relevance, snippet length cap.
- Unit for the helper: argument parsing and output shape (`agent/` helper is tested with a fake index).
- Live check (new file `scripts/knowledge_retrieval_check.py`, not locked): run `StalePrices` on the demo stack and confirm the investigate input includes the runbook text. Do not change `e2e/`.
- `tests/test_consistency.py` must pass: the alert names used in `kb/` must match the Grafana rules in `demo/grafana/alerting/`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-004 | Link an alert runbook to an alert rule so that its full content is used whenever that alert fires. | R |
| REQ-KNW-005 | Retrieve unlinked runbooks and docs by relevance rather than as full content. | R |
| REQ-ENG-142 | The system shall use a runbook linked to an alert rule in full and retrieve an unlinked runbook by relevance. | R |

## Notes

- Relevance here is full-text ranking (Postgres `tsvector`). Embeddings are not in scope; the spec does not require them.
- Search covers file names, paths and one-line summaries, as the spec describes for the Knowledge Bank. It is not a full-text match on the body (REQ-KNW-019 is outside this epic).
- Question: Where should alert links be set: front matter in `kb/` (plan), or the web app (M04) only? The front matter keeps `kb/` as the seed and is simpler now. **Default (applies unless the owner objects):** front matter in `kb/` (the seed), as the plan says.
- Question: The demo `kb/` names the alerts in text. Rename in the file or keep the text and add the key? **Default (applies unless the owner objects):** keep the text and add the key.
- Changing prompts needs `make build`. The alert names in `kb/` are checked against `demo/grafana/alerting/` by `tests/test_consistency.py`.
