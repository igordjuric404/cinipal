# Retention statement

Draft for product review (decision D11). The Settings page shows the text under "Statement" word for word, and the
contract template repeats it.

## Statement

Raw evidence is deleted 24 hours after an investigation closes: log lines, metric values, full tool outputs and the agent session files of the incident are removed from the Cinipal database and agent volumes. An investigation closes when its incident is resolved or its Slack channel is archived.

Redacted citation summaries, root causes and query details are kept after that, with no automatic expiry. Audit and Action History records are kept separately for 30 days.

Other agent session state is removed after it has been idle for `session_state_retention_days` (default 7 days).

What Cinipal learns (memories, wiki and tuning data) follows the `learned_knowledge_retention` setting. The default is `keep`: it stays until a person removes it. The other value, `expire_after_days`, records that learned knowledge should expire; automatic expiry is not yet enforced.

Messages already posted to Slack follow the Slack workspace's own retention settings.
