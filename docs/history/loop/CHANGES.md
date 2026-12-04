# Changes against the frozen spec

One line per change: time, what changed, why. A change to one of the 12 checks must also go into the morning report.

- 28 Nov 22:20. `Makefile`, target `e2e`: the three per-run settings now also go to the test run, not only to `up`. Why: the test stopped with "needs E2E_TEST_HOOKS=1". No check changed.
- 28 Nov 22:34. `Makefile`, target `up`: sets `STANDIN_INVITE_HUMAN=1`. Why: a plain start for a demo must invite the person to the incident channel.
- 28 Nov 21:35. Edit inside `e2e/` by the integration worker: `e2e/compose.yml` got an `environment:` block (`AGENT_MODE`, `E2E_TEST_HOOKS`, `LOKI_URL`, `PROM_URL`, `GRAFANA_URL` with defaults). Why: without it, step 0 always stops with exit code 2, because `LOKI_URL` is empty. No check changed.
- 28 Nov 21:28. Spec 4.3.1 added: where the event log holds the agent results, when the three agent events are logged, default service URLs, per-run settings through compose, preflight with the connector stopped. Why: the first build wave showed these points were open. No check changed.
- 28 Nov 21:25. Spec 4.1, mock history: older metric points are dropped; older log lines stay. Why: Prometheus rejects old samples by default, and no check needs old metric points.
