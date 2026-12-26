---
id: M11-06
title: Slack mentions: thread replies, thread context, links and asker identity
epic: M11
priority: P1
status: done
size: M
depends_on: [M11-03, M11-05, M07-09]
reqs: [REQ-SLK-003, REQ-SLK-004, REQ-SLK-011, REQ-SLK-021, REQ-SLK-033, REQ-SLK-045, REQ-WF-143, REQ-GEN-001, REQ-GEN-002, REQ-GEN-003, REQ-ENG-098]
---

## Goal
Make every @mention in a joined Slack channel get a threaded reply that links the investigation, keep thread context for follow-ups, read only what the app is allowed to read, never join private channels, and run the asker's investigation under the asker's access.

## Current state
- `connector/app/flow.py` `on_mention` answers only in incident channels. Other channels get a fixed reply. A mention starts an ask turn, not an investigation (GEN-001).
- `answer_question` resumes the channel's investigate session (`self.sessions`), not the Slack thread history (SLK-004).
- Answers post in the mention thread (`reply`), after a 'Looking...' message is edited (`messages.py` `ask_looking_message`, `ask_answer_message`). The root cause posts to the channel, not the request thread (GEN-002).
- The only link in output is a Grafana dashboard link (`messages.py`). There is no web app (GEN-003, ENG-098).
- The agent reads Loki and Prometheus with one shared read-only identity. The asker's access is not used (SLK-045, WF-143).
- Private channels: the stand-in creates public channels only (`standin/app.py`, `conversations_create` without `is_private`). The connector has no explicit private-channel rule.

## Scope
- Mention record table `slack_mentions` (org_id, channel_id, thread_ts, message_ts, asker_slack_user_id, linked_user_id nullable, session_id, investigation_id, status). Every `app_mention` in a joined channel gets a record and a reply in the mention thread, never silently dropped.
- Every reply that carries an investigation adds the link `{CINIPAL_PUBLIC_URL}/investigations/{id}` (GEN-003, SLK-003, ENG-098). Until the web app (M04) exists, the link target is a placeholder config value (see Notes).
- Thread context (SLK-004): before an ask turn, call `conversations.replies` for the thread and pass the last `SLACK_THREAD_CONTEXT_MESSAGES` messages (default 20) in the turn input. Channel session resume stays.
- Joined-only reads (SLK-011): keep a `slack_channels` table with `joined` flags. Never call `conversations.history` or `replies` on a channel not marked joined. A channel named in the question (`<#C…>`) is readable only if it is joined.
- Private channels (SLK-021): `join()` returns early for `is_private` channels and posts the manual-invite instruction instead.
- Progress and reply box (SLK-033): progress updates use `chat.update` in the mention thread. The answer message has a reply box (plain-text input plus a Send action) that posts a follow-up ask in the same thread.
- Asker identity (SLK-045, WF-143): an investigation started from Slack runs under the asker's linked account, using the M02 credential broker. An unlinked asker gets a message to link their account and no turn starts.
- GEN-001 (Slack part): an @mention that asks for an investigation (`@Cinipal investigate ...`) creates an investigation through the M11-03 service. Teams is M18.

## Acceptance criteria
- [ ] A mention in a joined channel always gets a reply in its thread (test with fake `app_mention` events, including one in a non-incident channel).
- [ ] The root cause and answer messages in a thread contain the investigation link (test asserts the URL text).
- [ ] A follow-up in the same thread sends the earlier thread messages (up to the configured count) in the ask input. The test asserts the input text.
- [ ] A `conversations.history` or `replies` call for a channel not marked joined is never made (fake client counts calls).
- [ ] `conversations.join` is never called for an `is_private` channel. The manual-invite message is posted instead.
- [ ] The progress message is updated with `chat.update`. The answer message contains the reply box block.
- [ ] An investigation started from Slack by an unlinked asker is refused with the link-account message and no turn starts. A linked asker's turn uses the linked identity (fake broker records the identity).

## Tests
- Unit (`tests/test_slack_mentions.py`): routing of app_mention, thread-context builder, joined-only read rule, private-channel rule, link text, reply box block shape.
- Unit (`tests/test_slack_identity.py`): asker to linked account mapping, unlinked refusal, linked credential passed to the fake broker.
- Live check (optional, unlocked): `scripts/slack_mention_check.py` against the test Slack workspace only, with synthetic data (CLAUDE.md, Kortix workspace rules).
- No change under `e2e/`. The locked `e2e/happy_path.py` and `e2e/ask_check.py` depend on current ask behaviour.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-SLK-003 | Resolve shall reply to every @Resolve mention in a joined channel and link the investigation it creates. | R |
| REQ-SLK-004 | Resolve shall keep thread context for follow-up @Resolve replies. | R |
| REQ-SLK-011 | Resolve shall read only channels it has joined and linked conversations it is asked about. | R |
| REQ-SLK-021 | Resolve shall never add itself to a private channel; a person must invite it. | R |
| REQ-SLK-033 | Traversal shall post findings in the thread where `@Traversal` was mentioned, with progress updates and a reply box. | T |
| REQ-SLK-045 | A Traversal investigation started from Slack shall run with the asker's access and shall post results where the investigation started. | T |
| REQ-WF-143 | A Slack or Teams investigation runs under the asker's access and posts its result where the investigation started. | T |
| REQ-GEN-001 | Both products shall start an investigation from a chat mention in Slack and Microsoft Teams. | R/T |
| REQ-GEN-002 | Both products shall post investigation output into the thread where the request was made. | R/T |
| REQ-GEN-003 | Both products shall link chat output to the full investigation in the web app. | R/T |
| REQ-ENG-098 | The system shall include a link to the full investigation in the web app in every chat-platform report. | T |

## Notes
- Cross-epic: asker-to-account mapping depends on M02 (credential broker). This ticket needs at least the mapping table. Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): Until a linked account exists, should Slack asks run under the org read-only identity (today's behaviour) or be refused? The spec says refuse-by-asker-access; the proposal is to refuse only for investigations and keep asks as they are today.
- Question: The link target before the web app exists. Options: Grafana dashboard link (today) or wait for M04. The ENG-098 requirement is P1 and depends on the web shell (M04). **Default (applies unless the owner objects):** the Grafana dashboard link until M04 ships.
- Risk: `on_mention` today answers only in incident channels. Changing it to every joined channel changes existing behaviour. The locked ask tests must be re-run after the change.
- Soft link: M02-04 (credential broker that runs the asker's investigation under their linked account); until then asks run under the org read-only identity as today, and Slack investigations are refused for unlinked askers.
- Soft link: M04-11 (investigation run view that the reply link points to); until then the link uses the CINIPAL_PUBLIC_URL placeholder.
