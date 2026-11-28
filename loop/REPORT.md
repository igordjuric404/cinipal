# Report: happy path, Saturday 28 Nov, 22:45

## What changed

The happy path works end to end on this laptop. One command starts a fake incident. A Slack channel opens. The bot joins and a headless Claude Code session starts by itself on the subscription token. The bot posts the root cause with real log lines, then a fix with Approve and Deny. A click runs the fix. The alert clears and the incident is marked resolved.

## What it means

The demo flow exists and runs in about 70 seconds from the fault to "resolved". It does not run on a remote machine yet, and there is no public link yet.

## Decisions for Milan

1. Give a VM, so the system can move to a remote machine.
2. Say go for the public page, and choose replay or live.

## Results

| Rung | What | Result |
|---|---|---|
| 1 | Demo system alone | 3 of 3 runs passed |
| 2 | Real agent alone | 3 of 4 runs passed; run 1 failed on the schema files (fixed), then 3 in a row |
| 3 | Full flow, recorded agent, replayed click | 3 of 3, then 1 of 1 after the restyle |
| 4 | Full flow, real agent, replayed click | 4 of 4, then 2 of 2 after the restyle |
| 5 | Full flow, real agent, Milan's own click | 1 of 1 |

Confidence that the flow works on this laptop: high for the replayed click (6 runs), medium for a person's click (1 run).

Counter-evidence and weak points:
- Check 2 (channel opens within 30 s of "firing") measured up to 24 s. Grafana waits about 20 s before it sends the webhook. Cause not found.
- After several test runs in a row, the agent sees the earlier faults in the logs and mentions them.
- The agent's read-only wall is soft: plain read commands run without an allow rule, and the Claude token is in the container's environment.
- A person's click ran once only.

## Step times (run with Milan's click)

Fault to firing 10 s. Firing to channel 14 s. Channel to root cause 15 s. Click to fix under 2 s. Fix to alert normal 8 s. Fix to recovery message 11 s.

## What is faked

- The incident tool is our own stand-in Slack app, not incident.io.
- The knowledge base is four hand-written Markdown files.
- The demo app, its logs and the false lead are ours.
- Night test runs replay a click; they do not click as a person.

## Changes to the checks

None. All edits near the test are in `loop/CHANGES.md`.

## How to run it

- `make up` starts everything. `make incident` starts a fake incident. Click Approve in the new `inc-...` channel. `make reset` cleans up.
