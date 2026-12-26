# Cinipal MVP. The spec is in docs/build-spec.md.
SHELL := /bin/bash
DC := docker compose
# Every make target runs the demo, so the demo connections get write access (D22).
export CINIPAL_DEMO_PROFILE ?= 1

# Locked e2e scripts read the legacy /events endpoint without credentials. Open that
# compatibility path only while an e2e target runs; it stays admin-only in make up.
ifneq ($(filter e2e%,$(MAKECMDGOALS)),)
export CINIPAL_LEGACY_EVENTS_OPEN ?= 1
endif

# make e2e AGENT=real|replay CLICK=inject|wait
AGENT ?= real
CLICK ?= inject

# Settings that one test run gives to the connector and the stand-in.
HOOKS := $(if $(filter inject,$(CLICK)),1,0)
INVITE := $(if $(filter wait,$(CLICK)),1,0)

.PHONY: help build up down ps logs incident reset preflight preflight-click e2e e2e-demo e2e-agent \
	test lint plan web-mock web-oidc-test smoke-control admin-create mocks-up mocks-down e2e-scenarios-hermetic demo-ready gate status

help:
	@echo "Run the system"
	@echo "  make up                      build what changed and start the system (the person is invited to incidents)"
	@echo "  make down | ps | logs        stop, list, show the last logs"
	@echo "  make build                   build every image, test images too"
	@echo "  make incident                start a random fake incident (SCENARIO=<kind> for one kind)"
	@echo "  make reset                   put orders-sync back to a clean state"
	@echo "  make demo-ready              after tests: wipe judge state, normal settings, reset, check end state (Slack)"
	@echo ""
	@echo "Fast checks (no Slack, no Claude, no cost)"
	@echo "  make test                    unit tests in tests/ (Python and web app)"
	@echo "  make lint                    ruff (Python), tsc (web app) and shellcheck (shell scripts)"
	@echo "  make web-mock                the web app on mock data, live reload: http://localhost:3102"
	@echo "  make mocks-up | mocks-down   start or stop the vendor API mocks and local stand-ins (M09-15)"
	@echo "  make web-oidc-test           the real web app with a test sign-in provider: http://localhost:3100"
	@echo "  make smoke-control           build the web image, verify imports, boot with Postgres and check /healthz"
	@echo "  make check-model-config     validate the configured primary and verification model credentials"
	@echo "  make admin-create ARGS=...   bootstrap the initial Admin user (e.g. ARGS='--email a@b.test')"
	@echo "  make plan                    rebuild the board in docs/plan/TRACKER.md and check the plan"
	@echo "  make e2e-demo                fault -> alert -> direct fix -> alert clears (demo system only)"
	@echo "  make e2e-scenarios-hermetic  demo phase of the 7-kind scenario test, no Slack (~17 min, KINDS=a,b)"
	@echo ""
	@echo "Tests that use Slack and/or Claude (real agent runs cost money and post to the test workspace)"
	@echo "  make preflight[-click]       check tokens, Slack, Docker, Claude and integration health"
	@echo "  make e2e-agent               one real investigate turn"
	@echo "  make e2e AGENT=real|replay CLICK=inject|wait   the happy path"
	@echo "  make e2e-strict              happy path plus container, session and leak checks"
	@echo "  make e2e-ask                 feature A (@Cinipal questions); runs must be 7+ min apart"
	@echo "  make e2e-runbook | e2e-runbook-discard        feature B (runbook drafts)"
	@echo "  make e2e-scenarios [PHASE=all|demo|agent] [KINDS=a,b]   feature C, all 7 kinds"
	@echo "  make e2e-scenarios-demo      demo phase only, but starts the whole stack (needs Slack tokens)"
	@echo "  make e2e-judges | e2e-judges-real             the judge button (wipes the judge state)"
	@echo "  make gate                    lint, test and every e2e test in order, then demo-ready"
	@echo ""
	@echo "VM"
	@echo "  make deploy HOST=...         deploy to a VM over SSH (docs/deploy.md)"
	@echo "  make status HOST=...         deployed commit, containers and connector health on the VM"
	@echo "  make e2e-remote HOST=...     the strict happy path on the VM"
	@echo "  make e2e-deploy              deploy to two simulated VMs and test them (~17 min)"
	@echo "  make bundle                  one file with the code for a VM, no .env"
	@echo ""
	@echo "Every e2e* target leaves test settings on. Run make up (or make demo-ready) after it."

build:
	$(DC) --profile build build agent-image
	$(DC) --profile test build

# Plain start for a demo: the person gets invited to each incident channel.
# Builds the agent image and the running services (cached layers make this quick), not the test images.
up:
	$(DC) --profile build build agent-image
	STANDIN_INVITE_HUMAN=1 $(DC) up -d --wait --build

# ---------------------------------------------------------------- fast checks
# tests/compose.yml: unit tests and ruff in Docker, with no network, no .env and the code read-only.
SHELLCHECK := docker run --rm -v "$(CURDIR)":/mnt:ro -w /mnt koalaman/shellcheck:v0.10.0 -S warning
SHELL_SCRIPTS := agent/bin/cinipal-agent agent/bin/cinipal-logs agent/bin/cinipal-metrics agent/bin/cinipal-knowledge \
	deploy/bootstrap.sh deploy/deploy.sh deploy/setup-vm.sh deploy/sim/entrypoint.sh e2e/lock.sh

test:
	$(DC) run --rm --build unit
	$(DC) run --rm --build web-unit

# Rebuild the generated board in docs/plan/TRACKER.md from the ticket files, then check the plan.
plan:
	PLAN_DIR="$(CURDIR)/docs/plan" $(DC) -f docker-compose.yml -f tests/compose.plan.yml run --rm --build unit python scripts/plan.py --write

lint:
	$(DC) run --rm --build unit ruff check --no-cache .
	$(DC) run --rm --build web-unit npm run typecheck
	$(SHELLCHECK) $(SHELL_SCRIPTS)
	@# Baseline: one old warning (SC2034, an unused variable) in the locked e2e/deploy_check.sh.
	$(SHELLCHECK) -e SC2034 e2e/deploy_check.sh

# The web app without any backend: mock sign-in, mock API, synthetic data (control/README.md).
web-mock:
	$(DC) --profile mock up --build web-mock

# Vendor API mocks and real local open-source stand-ins (M09-15).
mocks-up:
	$(DC) --profile mocks up -d --build

mocks-down:
	$(DC) --profile mocks down --remove-orphans

# The built web app, Postgres and a sign-in provider with synthetic accounts. No Slack, no model.
# `make up` puts the normal sign-in settings back.
web-oidc-test:
	CINIPAL_PUBLIC_URL=http://localhost:3100 CINIPAL_DEV_INSECURE_COOKIES=1 CINIPAL_OIDC_CLIENT_ID=cinipal \
	CINIPAL_OIDC_ISSUER=http://oidc-test:3101 CINIPAL_OIDC_CLIENT_SECRET= CINIPAL_OIDC_EXTRA_HOSTS= \
	$(DC) up -d --build --wait oidc-test web

# Build the production control-plane image, verify clean imports, boot with Postgres and check /healthz.
smoke-control:
	$(DC) build web
	$(DC) run --rm --no-deps --entrypoint python web -c "import control.main, control.app, control.cli"
	@trap '$(DC) stop web postgres >/dev/null 2>&1 || true' EXIT; \
	 $(DC) up -d --wait web && \
	 curl -fsS http://127.0.0.1:3100/healthz | grep -q '"ok":true' && \
	 echo "control /healthz OK"

# Bootstrap the initial Admin user for the default org (M04-02).
admin-create:
	$(DC) run --rm web python -m control.cli admin create $(ARGS)

# The demo phase of the scenario test with only lgtm and orders-sync running: no Slack, no Claude.
# (make e2e-scenarios-demo starts the whole stack, and the connector exits without Slack tokens.)
e2e-scenarios-hermetic:
	$(DC) up -d --build --wait lgtm orders-sync
	$(DC) run --rm e2e scenarios_check.py --phase demo $(if $(KINDS),--kinds $(KINDS))

# The judge guards live in Postgres. The recipes of the judge tests (locked, e2e/mk/tests-cd.mk)
# only wipe the old file, so they get this extra prerequisite.
.PHONY: judge-reset
judge-reset:
	-$(DC) stop connector
	$(DC) up -d --wait postgres
	$(DC) run --rm --no-deps -T connector python -m app.judge_reset

e2e-judges e2e-judges-real: judge-reset

# Back to the normal demo state after tests. The judge state is wiped with the connector stopped,
# so the connector does not write it back. Then normal settings (hooks off, the person invited),
# no faults, and a read-only check of the pinned button and the faults.
demo-ready:
	-$(DC) stop connector
	-$(DC) run --rm --no-deps -T --entrypoint sh connector -c 'rm -f /data/judge-state.json /data/judge-state.json.corrupt*'
	$(MAKE) judge-reset
	$(MAKE) up
	$(MAKE) reset
	$(DC) run --rm -v "$(CURDIR)/scripts:/checks:ro" e2e /checks/end_state.py

.PHONY: eval-gate eval-baseline
eval-gate:
	python3 scripts/check_backend_guard.py eval-gate
	python3 evals/gate.py --offline $(if $(BASE),--base $(BASE),)

eval-baseline:
	python3 evals/gate.py --write-baseline --results evals/results/recorded.json --baseline evals/baseline.json

# The full check before a deploy or a demo. Uses Slack and Claude (real agent runs cost money).
# Stops at the first failure. e2e-ask runs once, so its 7-minute spacing rule holds.
gate:
	python3 scripts/check_backend_guard.py gate
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) eval-gate
	$(MAKE) e2e-demo
	$(MAKE) e2e-strict
	$(MAKE) e2e-ask
	$(MAKE) e2e-runbook
	$(MAKE) e2e-runbook-discard
	$(MAKE) e2e-judges
	$(MAKE) e2e-judges-real
	$(MAKE) e2e-scenarios-demo
	$(MAKE) demo-ready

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
define connection_preflight
if $(DC) ps --status running --services web | grep -qx web; then \
	$(DC) run --rm -v "$(CURDIR)/scripts:/checks:ro" e2e /checks/health_check.py --preflight; \
else echo "Connection health: skipped (web is not running)"; fi
endef

.PHONY: check-model-config
check-model-config:
	$(DC) run --rm --no-deps -T --entrypoint python connector \
	  -c 'from app.backends import validate_production_backends; validate_production_backends()'

preflight: build
	-$(DC) stop connector
	$(DC) run --rm e2e preflight.py; slack_rc=$$?; $(DC) up -d connector; start_rc=$$?; \
	$(connection_preflight); health_rc=$$?; \
	if [ $$slack_rc -ne 0 ]; then exit $$slack_rc; fi; \
	if [ $$start_rc -ne 0 ]; then exit $$start_rc; fi; exit $$health_rc

preflight-click: build
	-$(DC) stop connector
	$(DC) run --rm e2e preflight.py --click; slack_rc=$$?; $(DC) up -d connector; start_rc=$$?; \
	$(connection_preflight); health_rc=$$?; \
	if [ $$slack_rc -ne 0 ]; then exit $$slack_rc; fi; \
	if [ $$start_rc -ne 0 ]; then exit $$start_rc; fi; exit $$health_rc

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
#   make bundle                                          dist/cinipal-bundle.tar.gz (code, no .env)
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

status:
	@test -n "$(HOST)" || { echo "usage: make status HOST=<ssh host> [SSH_CONFIG=<file>]"; exit 2; }
	ssh $(SSH_F) $(SSH_FRESH) "$(HOST)" 'cd ~/cinipal || exit 1; echo "commit: $$(cat DEPLOYED_COMMIT 2>/dev/null || echo unknown)"; docker compose ps --format "table {{.Service}}\t{{.State}}\t{{.Health}}"; echo; curl -fsS http://127.0.0.1:8070/healthz; echo'

deploy:
	@bash deploy/deploy.sh "$(HOST)" "$(SSH_CONFIG)"

bundle:
	@mkdir -p dist
	@c=$$(git rev-parse HEAD) \
	 && git archive --format=tar.gz --prefix=cinipal/ --add-virtual-file=cinipal/DEPLOYED_COMMIT:$$c \
	      -o dist/cinipal-bundle.tar.gz HEAD \
	 && echo "wrote dist/cinipal-bundle.tar.gz: commit $$c, no .env inside"

retention-sweep:
	docker compose run --rm connector python -m app.retention

# Only the VM may talk to Slack and Claude: the whole laptop stack is stopped first.
# After the test the VM goes back to the normal settings (hooks off, the person invited).
e2e-remote:
	@test -n "$(HOST)" || { echo "usage: make e2e-remote HOST=<ssh host> [SSH_CONFIG=<file>]"; exit 2; }
	@docker compose stop >/dev/null 2>&1 || true
	ssh $(SSH_F) $(SSH_FRESH) "$(HOST)" 'cd ~/cinipal || exit 1; make e2e-strict AGENT=real CLICK=inject; rc=$$?; make up >/dev/null 2>&1 || echo "make up failed on the VM"; exit $$rc'

# Night build tests (docs/history/night-plan.md). Each test file group has its own make file.
-include e2e/mk/*.mk
