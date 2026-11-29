# Night build tests for features C (scenarios), D2 (judge button) and D1 (deploy). LOCKED.
# Included by the root Makefile (-include e2e/mk/*.mk). Uses DC, AGENT and `build` from there.
# Each target gives the same settings to `up -d --wait` and to `run`, like the root `e2e` target.
#
#   make e2e-scenarios [AGENT=real|replay] [KINDS=a,b]   demo phase, then agent phase
#   make e2e-scenarios-demo [KINDS=a,b]                  demo phase only (no Slack, no Claude)
#   make e2e-judges                                      judge guards, replay agent
#   make e2e-judges-real                                 one real press, leak check
#   make e2e-deploy                                      deploy to simulated VMs (on the host)

#   PHASE=all|demo|agent   phase of e2e-scenarios (default all; the agent phase is skipped after a red demo phase)
#   LOCK_REQUIRED=0        only for the red runs before the first `make lock` (default 1: no lock = exit 3)

LOCK_REQUIRED ?= 1
PHASE ?= all
CD_ENV = AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0
CD_LOCK = -e E2E_LOCK_REQUIRED=$(LOCK_REQUIRED)
CD_SCEN_ARGS = $(if $(KINDS),--kinds $(KINDS))
# Guards: cooldown 120 s (check 5 and the connector restart of check 8 fit inside cooldown 1).
# Leak mode: hang 600 s, so the real agent's root cause comes before the hang reset.
CD_JUDGE_TIMERS = JUDGE_COOLDOWN_S=120 JUDGE_HANG_S=150 JUDGE_DAILY_CAP=2
CD_JUDGE_RUN = -e JUDGE_COOLDOWN_S=120 -e JUDGE_HANG_S=150 -e JUDGE_DAILY_CAP=2
CD_JUDGE_TIMERS_REAL = JUDGE_COOLDOWN_S=120 JUDGE_HANG_S=600 JUDGE_DAILY_CAP=2
CD_JUDGE_RUN_REAL = -e JUDGE_COOLDOWN_S=120 -e JUDGE_HANG_S=600 -e JUDGE_DAILY_CAP=2
CD_JUDGE_REPLAY = AGENT_MODE=replay E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 $(CD_JUDGE_TIMERS)
CD_JUDGE_REAL = AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 $(CD_JUDGE_TIMERS_REAL)

.PHONY: e2e-scenarios e2e-scenarios-demo e2e-judges e2e-judges-real e2e-deploy

e2e-scenarios: build
	$(CD_ENV) $(DC) up -d --wait
	$(CD_ENV) $(DC) run --rm $(CD_LOCK) e2e scenarios_check.py --phase $(PHASE) $(CD_SCEN_ARGS)

e2e-scenarios-demo: build
	$(CD_ENV) $(DC) up -d --wait
	$(CD_ENV) $(DC) run --rm $(CD_LOCK) e2e scenarios_check.py --phase demo $(CD_SCEN_ARGS)

# The judge state is wiped with the connector stopped, so no running process writes it back.
e2e-judges: build
	$(CD_JUDGE_REPLAY) $(DC) up -d --wait
	$(DC) stop connector
	$(DC) run --rm --no-deps -T --entrypoint rm connector -f /data/judge-state.json
	$(CD_JUDGE_REPLAY) $(DC) up -d --wait connector
	$(CD_JUDGE_REPLAY) $(DC) run --rm $(CD_LOCK) $(CD_JUDGE_RUN) e2e judge_check.py --mode guards

e2e-judges-real: build
	$(CD_JUDGE_REAL) $(DC) up -d --wait
	$(DC) stop connector
	$(DC) run --rm --no-deps -T --entrypoint rm connector -f /data/judge-state.json
	$(CD_JUDGE_REAL) $(DC) up -d --wait connector
	$(CD_JUDGE_REAL) $(DC) run --rm $(CD_LOCK) $(CD_JUDGE_RUN_REAL) e2e judge_check.py --mode leak

# Runs on the host. It builds and starts its own simulated VMs and runs `make up` at the end.
e2e-deploy:
	E2E_LOCK_REQUIRED=$(LOCK_REQUIRED) bash e2e/deploy_check.sh
