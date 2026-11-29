# Loop log

One line per turn: time, rung, result.

- 28 Nov 21:17 to 21:26. Wave 1. Four workers wrote the first code. Nothing run.
- 28 Nov 21:29 to 21:35. Wave 2. One integration worker fixed mismatches against the spec. Nothing run.
- 28 Nov 21:45. `go` from Milan. Docker up. Branch `mvp`, commit `fd72e30`.
- 28 Nov 21:47 to 21:51. Rung 1 (`make e2e-demo`): 3 of 3 runs passed, on the first try. Fault to "firing": 8.1 s, 14.1 s, 8.0 s. Fix to "normal": 9.1 s, 12.1 s, 12.1 s. Proof: `e2e/runs/20261128T204733Z-demo`, `...204805Z-demo`, `...204842Z-demo`.
- 28 Nov 21:47 to 21:51. Image builds: `standin`, `connector`, `agent` build. Agent image in replay mode gives a valid result for both turns. One fix: `agent/bin/nucipal-agent` no longer accepts empty input.
- 28 Nov 21:59 to 22:04. Rung 2 (`make e2e-agent`, real Claude run): 3 of 4 runs passed, the last 3 in a row. Run 1 failed before any model call: the CLI rejected `$schema` and `$ref` in the schema files. Fix: both schema files now have no `$schema`, `$defs` or `$ref`. Facts: `apiKeySource` is `"none"` with the subscription token; model `claude-sonnet-5-5`; one `investigate` turn takes 12 to 20 s. The `verify` turn resumed the same session and returned `recovered: true` (one run by hand).
- 28 Nov 22:10. Real Slack tokens in `.env`. Worker started: preflight, rung 3, rung 4.
- 28 Nov 22:10 to 22:33. Preflight (no click): pass. Rung 3: 3 of 3. Rung 4: 4 of 4, all 12 checks. Step times of the last run: fault to firing 8.1 s, firing to channel 19.8 s, channel to root cause 16.1 s, fix to alert normal 14.6 s, total 67.7 s. Fixes: message texts in `connector/app/messages.py`, one status text in `connector/app/flow.py`. 9 real Claude runs used.
- 28 Nov 22:22 to 22:28. Rung 5 (`make e2e AGENT=real CLICK=wait`): 1 of 1 run passed, all 12 checks, with Milan's own click in Slack (`click_source: slack`). Proof: `e2e/runs/20261128T212230Z-real-wait`.
- 28 Nov 22:35 to 22:45. Restyle of the Slack messages after `docs/slack-message-design.md`. 3 of 3 runs passed after it (1 replay, 2 real). Loop stopped: the rest needs a person.
- 28 Nov 22:50 to 23:00. `#incidents` channel in `standin/app.py`. 2 of 2 runs passed (1 replay, 1 real).
- 28 Nov 23:05 to 23:15. `#incidents` entry filled at resolve time (`standin/app.py`). 2 of 2 runs passed (1 replay, 1 real). `make demo-clean` built and removed again (Milan said no).
- 29 Nov 03:00 to 03:05. D1 by hand on a sim VM (`feat-d1`, commit `e1f6f07`): bootstrap 13 s (Docker 29.10.1, compose 5.8.1, nf_tables iptables works in the sim), `make deploy` 104 s with Docker already there, "reboot" back to healthy in 17 s, update deploy 7 s (stray files removed, `e2e/runs/` kept). Tree equals HEAD; hook 404; ports on 127.0.0.1.
- 29 Nov 03:08. D1 laptop `make e2e-strict` (real, inject): ALL PASSED, s1 to s8 (s5 now green: the connector has 17 env keys, none from the stand-in). 90 s. Proof: `e2e/runs/20261129T020645Z-strict-real-inject`.
- 29 Nov 03:08 to 03:20. D1 `make e2e-deploy` on commit `9f9f483`: ALL DEPLOY CHECKS PASSED (every check 1 to 8, 0 FAIL), 713 s. Fresh deploy 136 s (limit 1200), update 10 s (limit 300), reboot to healthy 14 s (limit 300), bundle + `setup-vm.sh` 151 s (limit 1200). Strict happy path on the VM 3 of 3 green (85 s, 98 s, 101 s), each with s1 to s8 pass. Proof: `e2e/runs/20261129T020822Z-deploy`. No token value in the evidence (scan by count). Lock: all OK. Laptop after: `make up`, `make reset`, 4 services healthy, hook 404.
