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
	@echo "make incident         start a fake incident (the fault in orders-sync)"
	@echo "make reset            put orders-sync back to a clean state"
	@echo "make preflight        check tokens, Slack, Docker and the Claude token"
	@echo "make preflight-click  the same, and wait for one real click in Slack"
	@echo "make e2e-demo         rung 1: the demo system alone"
	@echo "make e2e-agent        rung 2: the agent alone"
	@echo "make e2e              rungs 3 to 5: AGENT=real|replay CLICK=inject|wait"
	@echo "make down             stop the whole system"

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

incident:
	curl -fsS -X POST http://localhost:8080/admin/fault/nightly-price-import && echo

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

# Night build tests (docs/night-plan.md). Each test file group has its own make file.
-include e2e/mk/*.mk
