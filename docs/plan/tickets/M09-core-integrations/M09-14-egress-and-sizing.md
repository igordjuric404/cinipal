---
id: M09-14
title: Connector egress and sizing rules
epic: M09
priority: P1
status: dropped
size: S
depends_on: [M09-01]
reqs: []
---

## Goal

Record two deployment rules that the connectors depend on: BYOC alerts still reach PagerDuty from inside the customer network,
and the component that runs connectors has a stated minimum memory with a default.

## Current state

- PagerDuty is not integrated (M08 paging adapters). No PagerDuty egress rule exists.
- `docs/build-spec.md` line 260 sets the VM to 4 CPUs and 6 GB of free memory. `e2e/deploy_check.sh` line 769 requires 7 GiB of Docker
  memory. `e2e/` is locked: do not edit the file. The mismatch is recorded here, not changed.
- The reference sizes the Satellite at 8 GB (`docs/product/spec/01-integrations.md`, Satellite resource requirements).

## Scope

- Egress list: add the PagerDuty events host to the BYOC egress allowlist definition in the deployment docs and in the M17 gateway
  config. The rule is: telemetry may stay in-environment, but alerts derived from it may egress to PagerDuty (REQ-DEP-140). A test checks the list.
- Sizing: define the minimum memory for the connector and tool-server component as 8192 MB (the reference's ECS default). Put the number in
  the deployment doc (`docs/deploy.md`) and in one config value that a test reads. Do not change `e2e/deploy_check.sh`.

## Acceptance criteria

- [ ] The BYOC egress definition lists the PagerDuty events host as allowed; telemetry hosts (Loki, Prometheus) are not on the egress list (REQ-DEP-140).
- [ ] A test fails if the PagerDuty egress entry is removed.
- [ ] The connector/tool-server minimum memory is 8192 MB in one config value; the deployment doc states it (REQ-KNW-185).
- [ ] The conflict with `e2e/deploy_check.sh` (7 GiB for the whole VM) is written in the deployment doc as an open item, not fixed in `e2e/`.

## Tests

- Unit (`tests/test_egress_sizing.py`, new file): read the egress definition and the sizing value; assert the entries.
- No e2e change. `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.

- Cross-epic: REQ-DEP-140 belongs to M08 (PagerDuty paging adapter) and M17 (egress allowlist, BYOC). It is in M09 because the first connector egress rule is set here. Move it when M08/M17 start if they prefer.
- Cross-epic: REQ-KNW-185 is a deployment sizing rule (M17). Cinipal's VM is 4 CPUs and 6 GB (`docs/build-spec.md`), so the 8192 MB value is a new target, not today's VM.
- Waits on decision D5 ([DECISIONS.md](../../DECISIONS.md)): The locked `e2e/deploy_check.sh` requires 7 GiB; the new 8 GB target conflicts with the VM sizing in `docs/build-spec.md`. Which number is the rule?

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-140 | In a BYOC deployment, system telemetry may be kept in-environment, but alerts derived from it shall still egress to PagerDuty. | T |
| REQ-KNW-185 | Provide the Satellite with at least 8 GB of memory, with 8192 MB as the ECS default. | R |
