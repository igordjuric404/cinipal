---
name: triage-flow
description: When an alert fires and the affected service or failure mode is unclear.
# Description hint: Start with "When ..." and name the situation that should activate this skill.
---

## Procedure

1. Identify the alert window and the service named by the alert.
2. Compare the affected service's metrics and logs with the last known healthy window.
3. Record the evidence and escalate to the service owner before proposing a production change.
