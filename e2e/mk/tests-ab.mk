# Night tests, part 1 (docs/night-plan.md, docs/test-contract.md): the strict gate, feature A (ask),
# feature B (runbook), the lock.
# Included by the root Makefile (-include e2e/mk/*.mk). Uses DC, AGENT, CLICK, HOOKS, INVITE and `build` from there.
#   make e2e-strict [AGENT=real|replay] [CLICK=inject|wait]   the regression gate (default real, inject)
#   make e2e-ask [AGENT=real|replay]                          feature A
#   make e2e-runbook [AGENT=real|replay]                      feature B, incidents 1 (Edit) and 2 (Approve)
#   make e2e-runbook-discard                                  feature B, incident 3 (Discard), replay only
#   make lock                                                 write e2e/LOCK.sha256
# Options for every test target:
#   LOCK_REQUIRED=0   only for the red runs before the first `make lock` (default 1: no lock = exit 3)
#   ARGS="..."        more arguments for the test script, for example ARGS=--keep-going
# Replay runs (the mutation runs) always add --keep-going, so every check shows its result.

LOCK_REQUIRED ?= 1
ARGS ?=
AB_KEEP = $(if $(filter replay,$(AGENT)),--keep-going)
AB_RUN = $(DC) run --rm -e E2E_LOCK_REQUIRED=$(LOCK_REQUIRED) e2e

.PHONY: e2e-strict e2e-ask e2e-runbook e2e-runbook-discard lock

e2e-strict: build
	AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=$(HOOKS) STANDIN_INVITE_HUMAN=$(INVITE) $(DC) up -d --wait
	AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=$(HOOKS) STANDIN_INVITE_HUMAN=$(INVITE) $(AB_RUN) strict_check.py --agent $(AGENT) --click $(CLICK) $(AB_KEEP) $(ARGS)

e2e-ask: build
	AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 $(DC) up -d --wait
	AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 $(AB_RUN) ask_check.py --agent $(AGENT) $(AB_KEEP) $(ARGS)

e2e-runbook: build
	AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 $(DC) up -d --wait
	AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 $(AB_RUN) runbook_check.py --agent $(AGENT) $(AB_KEEP) $(ARGS)

e2e-runbook-discard: build
	AGENT_MODE=replay E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 $(DC) up -d --wait
	AGENT_MODE=replay E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 $(AB_RUN) runbook_check.py --agent replay --discard --keep-going $(ARGS)

lock:
	bash e2e/lock.sh
