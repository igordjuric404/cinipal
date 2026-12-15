# Needs a person

Updated Sunday 29 Nov, 10:50. Details are in `loop/REPORT.md`.

- A VM: Ubuntu 24.04, 4 vCPU, 8 GB RAM, public IPv4, SSH alias `cinipal-vm` with the key `~/.ssh/cinipal_vm`. Not a Tenderly cloud account. Then: `make deploy HOST=cinipal-vm`, then `make e2e-remote HOST=cinipal-vm` (`docs/deploy.md`).
- Four real clicks in Slack: Approve, Edit on a runbook draft (does the form open?), "Start a fake incident", and one `@Cinipal` question in an `inc-` channel.
- Invite the judges to the Slack test workspace.
- Ask the organizers whether Slack plus a video meets the public-link rule (demo link due 15:30).
- Before a live demo on the laptop: no tests in the 2 hours before it, or the agent mentions the test runs. The last test ended at about 10:45.
- Laptop demo only: keep the T7 drive connected and the laptop awake. Docker's disk is on that drive.
