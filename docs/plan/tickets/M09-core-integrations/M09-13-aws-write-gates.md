---
id: M09-13
title: AWS write and destructive gates
epic: M09
priority: P1
status: done
size: M
depends_on: [M09-11, M03-08]
reqs: [REQ-GOV-029, REQ-GOV-030, REQ-INT-057, REQ-INT-058]
---

## Goal

Register AWS write and destructive commands as two permission classes, each with Blocked, Needs approval or Always allow, and run a
write only when the write role's IAM policy and the connection's tool permission both allow it, in the connection's region.

## Current state

- No AWS write path. The write role is described in the reference (`docs/product/spec/01-integrations.md`, about line 1793) but not built.
- M03 (policy engine) provides Blocked / Needs approval / Always allow per tool and "unknown = blocked". This ticket registers AWS classes into it.
- The blueprint (rule 3) says writes never run inside a turn: they become proposals, and the action executor runs them after approval.

## Scope

- Two classes in the M03 registry: `aws.write` (create, update, put, modify, attach verbs) and `aws.destructive` (delete, terminate, remove,
  deregister, detach, purge verbs). Each has its own policy value (REQ-GOV-029, REQ-INT-058). A verb that matches neither is `aws.destructive` (default: blocked).
- Classification is by the operation name (for example `UpdateService`, `DeleteLogGroup`) against the two lists in a YAML file in the repo. Unknown names go to the stricter class.
- A connection with no tool permissions for a class runs no command of that class (REQ-GOV-029).
- Execution (M03 action executor only): M03 makes the write decision after the M03-08 demo gate passes. The adapter uses the connection's write role session (`write_role_arn`, same External ID); AWS IAM may further restrict it but cannot grant permission in place of M03 (REQ-GOV-030, REQ-INT-057). Any region outside the connection is refused.
- The IAM check is done by the AWS call itself (the write role has only the allowed actions). The tool server does not parse IAM policy text.

## Acceptance criteria

- [ ] `aws.write` and `aws.destructive` each accept Blocked, Needs approval or Always allow, and a change to one does not change the other (REQ-GOV-029, REQ-INT-058).
- [ ] A connection with no tool permission for a class runs no command of that class, and a test asserts no client call is made (REQ-GOV-029).
- [ ] A write runs only when the write role is set and the tool permission allows it; with either missing, nothing runs (REQ-GOV-030).
- [ ] A command outside the connection's regions is refused before any call (REQ-INT-057).
- [ ] An operation name in the destructive list (for example `DeleteLogGroup`) is governed by `aws.destructive`, not `aws.write` (REQ-INT-058).
- [ ] A name matching no list is classed `aws.destructive` and is blocked by default.
- [ ] AWS write tools are never offered to the agent; they appear only as proposals (blueprint rule 3).

## Tests

- Unit (`tests/test_aws_write_gates.py`, new file): classification table; two-class policy matrix; region refusal; no-permission no-call; write-role missing; stubbed AWS client.
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-029 | The AWS write and destructive command classes shall each take Blocked, Needs approval or Always allow, and a connection without tool permissions shall run no write commands. | R |
| REQ-GOV-030 | An AWS command shall run only when both the write role's IAM policy and the connection's tool permission allow it. | R |
| REQ-INT-057 | AWS write tools shall run only when the write role's IAM policy and the connection's tool permissions both allow the command, and only in a region of the connection. | R |
| REQ-INT-058 | An AWS command that removes resources shall be governed by a separate tool permission from update commands. | R |

## Notes

- Question: Verb lists: who owns the YAML (security or the product)? Proposal: product proposes, security reviews before the first release. **Default (applies unless the owner objects):** product proposes, security reviews before first release.
- Depends on M03 (policy engine) for the classes and on M09-11 for the write role. Writes are not runnable until M03's approval flow exists.
- Cross-epic: REQ-GOV-029 and REQ-GOV-030 are governance requirements in M03 terms; the registry entry lives in M03, the AWS classes here.
