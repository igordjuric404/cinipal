# Nucipal MVP. The spec is in docs/build-spec.md.
SHELL := /bin/bash
DC := docker compose

# make e2e AGENT=real|replay CLICK=inject|wait
AGENT ?= real
CLICK ?= inject

# Settings that one test run gives to the connector and the stand-in.
HOOKS := $(if $(filter inject,$(CLICK)),1,0)
INVITE := $(if $(filter wait,$(CLICK)),1,0)

.PHONY: help build up down ps logs incident reset preflight preflight-click e2e e2e-demo e2e-agent

help:
	@echo "make up               start the whole system"
	@echo "make incident         start a random fake incident (SCENARIO=<kind> for one kind)"
	@echo "make reset            put orders-sync back to a clean state"
	@echo "make preflight        check tokens, Slack, Docker and the Claude token"
	@echo "make preflight-click  the same, and wait for one real click in Slack"
	@echo "make e2e-demo         rung 1: the demo system alone"
	@echo "make e2e-agent        rung 2: the agent alone"
	@echo "make e2e              rungs 3 to 5: AGENT=real|replay CLICK=inject|wait"
	@echo "make down             stop the whole system"
	@echo "make deploy HOST=...  deploy to a VM over SSH (docs/deploy.md)"
	@echo "make bundle           one file with the code for a VM, no .env"
	@echo "make e2e-remote HOST=...  the strict happy path on the VM"

build:
	$(DC) --profile build build agent-image
	$(DC) --profile test build

# Plain start for a demo: the person gets invited to each incident channel.
up: build
	STANDIN_INVITE_HUMAN=1 $(DC) up -d --wait

down:
	$(DC) down

ps:
	$(DC) ps

logs:
	$(DC) logs --tail=100

# A random fake incident, or one kind: make incident SCENARIO=db-pool-exhausted
# The random pick skips supplier-outage: it has no fix, so it shows no Approve button.
# Use SCENARIO=supplier-outage (or SCENARIO=random for all 7 kinds) to show it.
FIXABLE_KINDS := stale-price-import supplier-rate-limit db-pool-exhausted bad-feature-flag queue-consumer-stuck webhook-key-rotated
incident:
	curl -fsS -X POST -H 'Content-Type: application/json' -d '{}' http://localhost:8080/admin/fault/$(or $(SCENARIO),$(shell printf '%s\n' $(FIXABLE_KINDS) | awk 'BEGIN{srand()} {a[NR]=$$0} END{print a[int(rand()*NR)+1]}')) && echo

reset:
	curl -fsS -X POST http://localhost:8080/admin/reset && echo

# The preflight runs with the connector stopped: only one Socket Mode process may be connected.
preflight: build
	-$(DC) stop connector
	$(DC) run --rm e2e preflight.py; rc=$$?; $(DC) up -d connector; exit $$rc

preflight-click: build
	-$(DC) stop connector
	$(DC) run --rm e2e preflight.py --click; rc=$$?; $(DC) up -d connector; exit $$rc

e2e-demo:
	$(DC) up -d --build --wait lgtm orders-sync
	$(DC) run --rm e2e demo_check.py

e2e-agent:
	$(DC) --profile build build agent-image
	$(DC) up -d --build --wait lgtm orders-sync
	$(DC) run --rm e2e agent_check.py

e2e: build
	AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=$(HOOKS) STANDIN_INVITE_HUMAN=$(INVITE) $(DC) up -d --wait
	AGENT_MODE=$(AGENT) E2E_TEST_HOOKS=$(HOOKS) STANDIN_INVITE_HUMAN=$(INVITE) $(DC) run --rm e2e happy_path.py --agent $(AGENT) --click $(CLICK)

# Deploy to a VM (docs/deploy.md). A deploy/ folder exists, so these must be .PHONY.
#   make deploy HOST=<ssh host> [SSH_CONFIG=<file>]       laptop -> VM over SSH, prints "ready"
#   make bundle                                          dist/nucipal-bundle.tar.gz (code, no .env)
#   make e2e-remote HOST=<ssh host> [SSH_CONFIG=<file>]  the strict happy path on the VM
# HOST counts only from the command line (or DEPLOY_HOST), never from the shell's own HOST.
ifneq ($(origin HOST),command line)
HOST := $(DEPLOY_HOST)
endif
SSH_CONFIG ?=
SSH_F = $(if $(SSH_CONFIG),-F "$(SSH_CONFIG)")
# A fresh SSH login, never a shared one (a reused login may lack the docker group).
SSH_FRESH = -o ControlMaster=no -o ControlPath=none

.PHONY: deploy bundle e2e-remote

deploy:
	@bash deploy/deploy.sh "$(HOST)" "$(SSH_CONFIG)"

bundle:
	@mkdir -p dist
	@c=$$(git rev-parse HEAD) \
	 && git archive --format=tar.gz --prefix=nucipal/ --add-virtual-file=nucipal/DEPLOYED_COMMIT:$$c \
	      -o dist/nucipal-bundle.tar.gz HEAD \
	 && echo "wrote dist/nucipal-bundle.tar.gz: commit $$c, no .env inside"

# Only the VM may talk to Slack and Claude: the whole laptop stack is stopped first.
# After the test the VM goes back to the normal settings (hooks off, the person invited).
e2e-remote:
	@test -n "$(HOST)" || { echo "usage: make e2e-remote HOST=<ssh host> [SSH_CONFIG=<file>]"; exit 2; }
	@docker compose stop >/dev/null 2>&1 || true
	ssh $(SSH_F) $(SSH_FRESH) "$(HOST)" 'cd ~/nucipal || exit 1; make e2e-strict AGENT=real CLICK=inject; rc=$$?; make up >/dev/null 2>&1 || echo "make up failed on the VM"; exit $$rc'

# Night build tests (docs/night-plan.md). Each test file group has its own make file.
-include e2e/mk/*.mk
