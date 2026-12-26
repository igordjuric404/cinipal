---
name: deployment-monitoring
description: When a deployment is in progress or new errors appear after a rollout.
# Description hint: Start with "When ..." and name the situation that should activate this skill.
---

## Procedure

1. Confirm the release identifier and exact production scope in the deployment record.
2. Compare error rate, latency, and saturation against the pre-deploy baseline.
3. If the rollout breaches its stop criteria, record the evidence and ask the release owner to approve any rollback.
