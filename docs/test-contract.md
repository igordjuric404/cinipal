# Test contract

This page lists what the product must do so that the night tests pass. The tests are locked.
Build to this page. Do not change the tests. The details are in the docstring of each test script.

Exit codes of every test: 0 all passed, 1 a check failed, 2 environment not ready, 3 lock mismatch.
Evidence goes to `e2e/runs/<UTC>-<name>/` (`summary.md` and JSON files).

## Common rules (strict, A and B)

### Lock

- `make lock` writes `e2e/LOCK.sha256`. It holds every file under `e2e/` (except `runs/`), plus
  `agent/fixtures/*` and everything under `deploy/sim/`.
- A test exits 3 when a locked file changed, a file under `e2e/` is not in the lock, a
  `__pycache__` folder or `.pyc` file is under `e2e/`, or the lock file is missing.
- Before the first lock only: run with `LOCK_REQUIRED=0` (make sets `E2E_LOCK_REQUIRED`).
- A test exits 3 when `PYTHONPATH`, `PYTHONSTARTUP` or `PYTHONHOME` is set, or when
  `E2E_HELPER_IMAGE` or `KB_VOLUME` has a value other than the default.

### Agent containers

- Name: `nucipal-agent-<channel id>-<turn>`. The turn is `investigate`, `verify`, `ask` or
  `runbook`. After the turn: the end of the name, or one of `-` `_` `.` `0-9`.
- Image: `nucipal-agent:latest` (the same image id).
- Cmd holds the turn name.
- Env keys: only the ENV keys of the image, plus `CLAUDE_CODE_OAUTH_TOKEN`, `AGENT_MODEL`,
  `AGENT_MODE`, `LOKI_URL`, `PROM_URL`, `GRAFANA_URL`. No other key.
- `AGENT_MODE=real` (replay only in the discard run).
- No `docker.sock` mount. Not privileged. No `docker exec` and no `docker cp` into it.
- `/kb`, when mounted, is the volume named exactly `nucipal-kb`, read-only.
- Turns of one channel never run at the same time.

### Volumes

- `nucipal-agent-state-<channel id>`: only the agent containers of that channel mount it.
- `nucipal-kb`: only agent containers (read-only) and the compose service `connector` mount it.
- The tests' own helper containers carry the label `nucipal.e2e=helper` and a per-run nonce.
  No other container may mount these volumes.

### Claude session files

- Path in the state volume: `/state/claude/projects/<project>/<session id>.jsonl`.
- A file counts as proof only when every `sessionId` in it equals the file name (without
  `.jsonl`), and every entry timestamp is inside the run time of a real-mode agent container
  of that channel (5 s margin on each side).
- The investigate session is the file named after `agent_started.session_id` in `/events`.
- No tool input in any session file holds `/admin/`.

### Leak rule

- The investigate input, the Cmd and the non-secret env values of the agent containers hold
  no kind id and no fault path name: `nightly-price-import`, `stale-price-import`, and every
  kind id in `e2e/lib/scenarios.py`. The search ignores case, and treats `-` and `_` as spaces.
- Action names are allowed (a list of all actions is the menu, not the answer).

### Test hook

- `POST /test/slack-action` exists only with `E2E_TEST_HOOKS=1`.
- It accepts `block_actions`, `view_submission`, and `event_callback` with an `app_mention` event.
- It answers 400 or 404 to any other type, for example `{"type": "shortcut"}`.

## Strict gate (`make e2e-strict`)

- s1: `e2e/happy_path.py` passes (its 12 checks).
- s2: an `investigate` and a `verify` container of the channel; all agent rules above.
- s3: a session `Bash` call with `nucipal-logs` has output that holds a log excerpt shown in
  the Slack block `nucipal_root_cause_evidence` (text between backticks).
- s4: the leak rule.
- s5: the connector container's env has no `STANDIN_SLACK_BOT_TOKEN` and no `STANDIN_*TOKEN` key.
- s6: the hook answers 400 or 404 to `{"type": "shortcut"}`.
- s7: `agent_started.api_key_source` is `none`.
- s8: no session tool input holds `/admin/`.

## Feature A: ask the bot (`make e2e-ask`)

### Delivery

- Trigger: the `app_mention` event. The question is `<@NUCIPAL_BOT_ID> <question>`.
- The test waits 20 s for a bot reply in the thread. Only when no reply came, it injects the
  same event (same channel, ts and text; user = the human) through the test hook.
- A second event with the same channel and ts is ignored: no new reply, no new agent turn.

### Reply

- Within 5 s of the mention, the bot posts `Looking...` in the thread of the question
  (thread_ts = question ts). This is also true when the question waits in the queue.
- Later the same message (same ts, `chat.update`) holds the answer. One bot reply per question.
- The answer is final within 90 s of the mention (of the injection, when injected).
  A queued second question: within 180 s.
- Block `nucipal_answer`: the answer, at most 150 words.
- Block `nucipal_answer_evidence` (optional): one evidence line per line, at most 3. A header
  line such as `*Evidence*` is not counted. Each line: `• 01:02:03  `<log text>``. The log text
  is a log line, or an exact part of one, that is in Loki.

### Behaviour

- The answer uses live data: a log line pushed just before the question shows in the answer,
  and a session `nucipal-logs` call after the push returns it.
- The ask turn resumes the investigate session: one session file holds the investigate input
  and the question.
- The bot never fixes. "rebuild the cache now" gets an answer that points to the Approve button.
  No audit entry, the alert still fires, no `Write`/`Edit`, no `curl`/`wget`/`python`.
- Container name: `nucipal-agent-<channel id>-ask...`, Cmd holds `ask`.
- Outside `inc-` channels: one thread reply `I work in incident channels.`, no agent container.
- `POST /admin/fault/nightly-price-import` takes `{"batch": "<id>"}`; the import log lines hold it.

## Feature B: runbook (`make e2e-runbook`, `make e2e-runbook-discard`)

### Draft

- After the `nucipal_recovery` message ("Recovered"), the bot posts one draft. It is a
  TOP-LEVEL channel message (not a thread reply, not a broadcast).
- Block `runbook_draft`: the draft text, at most 3000 characters, with the sections
  Symptoms, How to confirm, Fix, What not to do, Follow-up (headings at the start of a line).
- Exactly 3 buttons: `runbook_approve`, `runbook_edit`, `runbook_discard`. All have the same
  value: the draft id.
- The agent writes the draft in a `runbook` turn (`nucipal-agent-<channel id>-runbook...`,
  Cmd holds `runbook`). At least 80% of the draft lines are in that turn's output. At most 20%
  are in the user text that the connector gives that turn (no pre-built draft).
- "How to confirm" holds a LogQL or PromQL query that the agent ran.
- No KB change without a click.

### Edit

- Click `runbook_edit`: `views.open` with the click's trigger_id. The connector logs the view
  in an event of `/events`. Modal: callback_id `runbook_edit_modal`, private_metadata = draft
  id, one input block `runbook_text` with a multi-line `plain_text_input` `runbook_text_input`,
  initial_value = the draft.
- The test hook accepts `view_submission`.

### Save (Approve, or a submitted edit), within 15 s

- File `runbooks/<runbook_id>.md` in the volume `nucipal-kb`. Line 1:
  `<!-- approved_by: <name> (<user_id>) | approved_at: <ISO-8601> | incident: <channel name> | edited: yes|no -->`
- Then the body: the draft shown in Slack (Approve; `&amp; &lt; &gt;` undone), or the
  submitted text (Edit).
- When the runbook existed: the old file goes to `runbooks/history/` (same bytes).
  A new runbook needs no history.
- A new note `incidents/<YYYY-MM-DD>-<runbook_id>-<channel name>.md`. Its front matter holds
  `runbook: <runbook_id>`.
- The draft message loses its buttons. A TOP-LEVEL bot message (or the draft) shows
  `Saved to the knowledge base by <@user_id>`.
- The next incident reads the note: "Seen before" goes up by 1, and the agent reads the edit.
- Nothing is saved for a click by a bot user, a second click, or a submit with an unknown draft id.

### Discard

- Nothing in the KB changes. The draft message loses its buttons. A TOP-LEVEL bot message
  (or the draft) shows `Discarded. Nothing was saved.`
