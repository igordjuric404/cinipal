# Test disputes

Builders write here when a locked test looks wrong. Only the test writer changes a test.

## A3 evidence window is shorter than the A1 question (feature A, 29 Nov 04:09)

- Where: `e2e/ask_check.py:307` sets the Loki window for evidence to `t_fault - 60` until now.
  `e2e/ask_check.py:322` asks "which supplier feed had a checksum mismatch in the last 5 minutes?".
- What happened: run `e2e/runs/20261129T030656Z-ask-real` (feat-a worktree) started right after run
  `20261129T030301Z-ask-real`. The earlier run's test line `feed=feed-e38205` (03:03:42) was 4 min 9 s
  before the new question (03:07:51), so it was inside "the last 5 minutes". The bot quoted both lines.
  That answer is correct, but A3 failed: "evidence not found in Loki" for the older line, because it is
  before `t_fault - 60` of the new run.
- Effect: two `make e2e-ask` runs less than about 5 minutes apart can fail A3 with a correct answer.
- Suggested fix (test writer): use `t_push - 300` (or `t_fault - 360`) as the start of the window for
  the A1 question, or ask about a shorter time ("in the last minute").
- What I do meanwhile: I start each `make e2e-ask` run at least 7 minutes after the previous run's
  test line. I did not change the product to hide lines from before the incident.
