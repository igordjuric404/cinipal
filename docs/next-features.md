# Next features (decided by Milan, 28 Nov 2026, 23:05; not built yet)

Milan chose these three. Build them only when he says go. Order to build: A, then B, then C. They touch the same files (`connector/app/`, `agent/`), so build them one after the other, never in parallel. Only one test run can use the Docker stack at a time.

Each feature keeps the 12 checks of `docs/build-spec.md` green. Each one gets its own new test script; the existing test does not change.

Not chosen: the clean-up command before a demo (`make demo-clean`), the showcase page (the public link will be a screen-recorded video), the pull request step, a real incident.io account, the Grafana MCP server.

## A. Ask the bot questions in the incident channel

What the person sees: in an `inc-` channel, someone writes "@Nucipal why not just restart?". The bot answers in a thread under the question within about 30 s, with log lines as evidence.

- Trigger: the `app_mention` event (already subscribed in the Slack app). Only in `inc-` channels. Elsewhere the bot replies once: "I work in incident channels."
- The bot first posts "Looking..." in the thread, then updates that message with the answer.
- The answer comes from a headless Claude session in a new agent mode `ask`. It resumes the incident's session, so it knows the investigation. Same read-only tools as `investigate`. Answer: at most about 120 words, plus up to 3 evidence lines. Time limit: 90 s.
- The `ask` mode can never run a fix. If the person asks it to fix something, it points to the Approve button.
- Two questions at the same time in one channel: answer them one after the other.
- Test: a new script `e2e/ask_check.py`. It posts a question that mentions the bot, waits for the thread answer, and checks that the answer exists, has evidence that is found in Loki, and that nothing was written (audit list empty). Open point: Slack may not send `app_mention` for a message posted by another bot. If so, the test injects the event through the test hook, like the click.

## B. Runbook at the end of the incident, approved by a person

What the person sees: after "Recovered", the bot posts a draft runbook for this incident with three buttons: Approve, Edit, Discard. Approve saves it to the knowledge base. Edit opens a Slack form with the text, the person changes it and saves. The bot then posts "Saved to the knowledge base by <name>". The next incident of the same kind says "seen 7 times" and uses this runbook.

- Draft: written by the agent in a new mode `runbook`, resuming the incident's session. Sections: symptoms, how to confirm (the queries it used), the fix action, what not to do (for example "do not restart"), follow-up. Fictional data only. Short enough for one Slack message (Slack text field limit: 3000 characters).
- Edit: a Slack modal (`views.open` with the click's `trigger_id`), one multi-line text field filled with the draft. On submit, save the edited text.
- Save: as a Markdown file in the knowledge base, with who approved it and when. The knowledge base must be a mounted folder (not baked into the agent image), so the next session reads the new file. Also add one incident note, so the "seen N times" count goes up.
- Nothing is saved without a click. Discard saves nothing and says so.
- If no runbook exists for this kind of incident yet (see C), the draft is a new runbook. If one exists, the draft is an update, and the message says what changed.
- Test: a new script `e2e/runbook_check.py` with injected clicks: one run with Approve (file saved, count goes up), one with Edit (an injected form submit; the saved file holds the edited text), one with Discard (nothing saved).

## C. Many random fake incidents

What the person sees: `make incident` starts a random incident from a set of about 6 kinds. `make incident SCENARIO=<name>` starts a chosen one. Each kind has its own alert, its own channel name, its own root cause and its own fix. The agent investigates each for real; nothing is scripted.

- Set of kinds (all fictional, company Acme, services `orders-sync` and `payment-webhook`):
  1. Stale prices (today's incident). Fix: rebuild the price cache.
  2. Database connection pool used up in `orders-sync`. Fix: restart the worker pool.
  3. A bad feature flag turned on (for example `new_checkout_pricing`), errors go up. Fix: turn the flag off.
  4. Order queue backlog, the consumer is stuck. Fix: restart the consumer.
  5. Supplier API rate limit (HTTP 429), sync falls behind. Fix: lower the sync rate.
  6. Payment webhook signing key rotated, webhooks fail. Fix: reload the key.
- Each kind needs: a fault endpoint (`POST /admin/fault/<kind>`), its log lines (with one false lead), a metric, a Grafana alert rule, one fix action from a fixed list, and a fix endpoint (`POST /admin/fix/<action>`).
- Fix actions stay a fixed list in plain code. The agent picks an action by name. The connector maps the name to the endpoint. An action that is not on the list gets no Approve button, only "needs a person".
- Some kinds have a runbook in the knowledge base, some do not (first time seen). This pairs with B: the first time, the agent works from logs alone and drafts a new runbook; the second time it uses the approved runbook.
- Background noise: harmless random warnings in the logs, so the cause is not too easy to find.
- The agent's result schema gets the new components and actions.
- Test: a new target `make e2e-scenarios` runs each kind once with the real agent and an injected click. It checks: the alert fires, the channel opens, the root cause names the right component, the proposed action is the right one, and the alert clears after the fix. The 12-check test stays on stale prices.
- Cost: each kind uses 2 to 3 real Claude runs per test run.
