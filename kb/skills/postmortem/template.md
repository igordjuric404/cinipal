---
skill: postmortem
incident: <incident-id>
---

# Postmortem: <title>

## Summary
<One-paragraph summary of what happened, what caused it, and how it was resolved.>

## Impact
<User-facing and service impact, affected services, and duration.>

## Timeline
- <UTC timestamp> — <event> (`evidence_ref`)

## Root cause chain
1. <trigger / upstream condition> (`evidence_ref`)
2. <intermediate mechanism> (`evidence_ref`)
3. <observable symptom / alert> (`evidence_ref`)

## Detection
<How the incident was detected, alert name, and time to detect.>

## What went well
- <what helped limit impact or speed up recovery>

## Follow-up
- <lasting engineering fix, owner, and target>

## Suggested alerts
<!-- Plain text for a person to copy; grounded in metrics/labels seen in cited evidence. -->
- **<alert name>** — `<expression>` — <why> (`evidence_ref`)

## Suggested tests
<!-- Grounded in cited evidence from this incident. -->
- <test description> (`evidence_ref`)
