---
id: M10-12
title: Link investigations to Issues
epic: M10
priority: P1
status: done
size: S
depends_on: [M01-01]
reqs: [REQ-WF-122]
---

## Goal

When an investigation's root cause matches an open Issue, link the investigation to that Issue; when it finds a new worthy problem, create the Issue. The match uses the root-cause summary and the component of the investigation.

## Current state

- No Issue model exists. `connector/app/flow.py` has no issue concept.
- The root cause and component are in the investigate result: `agent/schema-investigate.json` (root cause summary and component enums), logged as `root_cause_posted` in `events.jsonl` (`flow.py` about line 214).
- Incident notes (`kb/incidents/*.md`) link to runbooks by `runbook:` front matter only.

## Scope

- Tables in the M01 store: `issues(id uuid pk, org_id uuid not null, title text, component text, status text check in (open, fix_in_progress, resolved), root_cause_summary text, created_at, updated_at)` and `issue_links(org_id, issue_id, investigation_id, match_reason text, linked_by text check in (agent, person), created_at, primary key (issue_id, investigation_id))`.
- Match step: after `root_cause_posted`, a deterministic match on `component` plus a text similarity of the root-cause summary against open issues (threshold in config). Above the threshold, link. Below, the agent proposes a new issue as a `issue_create` proposal (M10-03 lifecycle) and a person approves.
- A link is visible on the investigation result: the root cause message shows "Issue: <title>" when linked.
- A person can unlink (REQ-WF-122 text says the agent links; the unlink action is needed for a wrong link and is a small button).

## Acceptance criteria

- [ ] An investigation with the same component and a similar root-cause summary to an open issue is linked to it, and the link records `match_reason` (REQ-WF-122).
- [ ] An investigation with no match creates a proposal for a new issue, not an issue row (blueprint rule 3 and M10-03); after approval the issue exists.
- [ ] A second investigation with the same root cause links to the same issue (no duplicate issue).
- [ ] Unlink removes the link and records who unlinked it.
- [ ] Issue rows carry `org_id`.

## Tests

- Unit (`tests/test_issue_link.py`, new): matching threshold, component mismatch, duplicate prevention, proposal path.
- Live check (new file `scripts/issue_link_check.py`, not locked): two demo incidents of the same kind link to one issue.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-122 | Resolve links an investigation to an existing Issue when evidence points to the same cause, and creates an Issue when it finds a new worthy problem. | R |

## Notes

- Issues as a product area (lifecycle, Issue timeline, tracking the fix, grouping alerts, the Issues page) are M15 (WF E7, E8, E9). This ticket only creates the link and the create proposal, so M15 has a model to build on. Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): Should the `issues` table be created here or in M15? The plan creates it here because the requirement is assigned to M10.
- The match is deterministic (component and text), and an LLM judgement is an optional later step. The spec says "when evidence points to the same cause"; the plan treats that as a similarity threshold, which is a judgement call.
- Demo kinds share one alert on purpose (see `CLAUDE.md`). Two different root causes under the same alert must not link: the component check protects this. Do not put kind ids in `connector/` or `agent/prompt-*.md` (`tests/test_consistency.py`).
- Soft link: M07-06 (typed root-cause and report sections used by the match); until then the match uses the root-cause text the investigate schema already returns.
