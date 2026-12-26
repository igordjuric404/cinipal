---
id: M04-12
title: Investigation start paths (composer and Deep Investigation)
epic: M04
priority: P1
status: done
size: S
depends_on: [M04-11, M07-09]
reqs: [REQ-WEB-006, REQ-WEB-007]
---

## Goal

Give people three ways to start an investigation from the web app besides an alert: a composer that takes a free-text
question or a pasted incident and extracts the entities and time window from it, and a Deep Investigation button in
the chat window, where typing `/rca` escalates a standalone chat into an investigation.

## Current state

- No composer and no standalone chat session. Incidents start only from a Grafana alert through `standin/app.py`
  `POST /alert`.
- `GEN-001` (a chat session type) is named in the gap note for WEB-006 but is not in this master epic's list. See Notes.

## Scope

- Composer on the Investigations page (`control/web/src/composer/`): text area accepts a question or a pasted
  incident; `POST /api/v1/investigations/extract` (new) returns entities (service, environment, alert name, error
  strings) and a time window (start, end, source of the window: explicit or inferred). The extraction is a small
  model call or a deterministic parser for the first version; the owner picks (see QUESTION).
- The composer's confirm step shows the extracted entities and window, editable, before the investigation starts.
  Start calls `POST /api/v1/investigations` with `source = 'manual'` (M04-10 rules).
- Chat window (`control/web/src/chat/`): Deep Investigation button starts an investigation from the chat's
  context; `/rca` typed in the chat escalates the chat into an investigation and links both ways.
- Chat session type: `chats` table (`id`, `org_id`, `owner_user_id`, `created_at`), with `escalated_investigation_id`
  set when escalated. Minimal here: the chat messages are M11's scope.
- Role check: `investigations.run` (Member or higher). Without it the composer is disabled.

## Acceptance criteria

- [ ] Pasting a Grafana alert text into the composer returns extracted service and time window, shown for confirmation before start.
- [ ] A question with no time phrase gets the default window and the window source is recorded as `inferred`.
- [ ] Confirm starts exactly one investigation with `source = 'manual'` and the extracted fields stored.
- [ ] Deep Investigation in a chat creates one investigation and sets `escalated_investigation_id`; pressing it twice does not create a second one.
- [ ] Typing `/rca` in a chat escalates the chat; a message `/rca` in a chat already escalated links to the existing investigation and creates none.
- [ ] A user without `investigations.run` cannot start either path (disabled in UI, 403 on the API).
- [ ] Extraction output is validated: a window with end before start is rejected with 422.

## Tests

- Unit tests in `tests/`: window validation, extraction output schema, `/rca` idempotency, double-click idempotency
  key, role check. The model call is replaced by a fake extractor. No network.
- Web component tests for the composer confirm step (mocked API).
- Integration test `control/tests/test_start_paths.py` (new folder).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WEB-006 | The Resolve chat window shall offer a Deep Investigation button, and typing `/rca` shall escalate a standalone chat. | R |
| REQ-WEB-007 | The Traversal composer shall accept a free-text question or a pasted incident and shall extract entities and a time window from it. | T |

## Notes

- Priority P1. Small ticket (S) by design; chat messages and the Slack side of chats belong to M11.
- Cross-epic: the chat session type is the M11 chat model and GEN-001 in the gap maps. This ticket adds only what
  escalation needs. Keep the table name `chats` aligned with M11.
- Cross-epic: the composer's extraction is an LLM task, so it uses the model layer of M13 (per-turn model). Until M13
  it can run on the existing agent image.
- Question: Is the composer extraction a deterministic parser (first version) or a model call? The spec says **Default (applies unless the owner objects):** a deterministic parser first.
  "extracts entities and a time window" with no method. Assumed: model call behind a fake in tests.
- Question: GEN-001 is cited in the gap note but is not one of M4's 49 requirements. Confirm whether the chat type **Default (applies unless the owner objects):** exclude it; no change to M4 scope.
  should move to M11 entirely, with this ticket depending on it.
- Depends on M07 for the investigation start API and follow-up semantics. Dependency on M11 is avoided on purpose
  (M11 depends on M4), so the chat table is created here only if M11 is not yet built.
