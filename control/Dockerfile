# The web app and its API: React + Vite built to static files, served by FastAPI on port 3100.
# Stages web-dev and web-test are used by the compose services web-mock and web-unit.
FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS web-deps
WORKDIR /web
COPY control/web/package.json control/web/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY control/web ./

FROM web-deps AS web-dev
CMD ["npm", "run", "dev"]

FROM web-deps AS web-test
CMD ["npm", "test"]

FROM web-deps AS web-build
RUN npm run build
# The mock API must never ship.
RUN ! grep -rlE "mockServiceWorker|identity-provider|cinipal-mock" dist

FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS query-parser
WORKDIR /parser
COPY tools/package.json tools/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /srv
COPY control/requirements.txt .
COPY requirements-runtime.lock /req/runtime.lock
RUN pip install --no-cache-dir -c /req/runtime.lock -r requirements.txt
# Shared connector modules keep their import name, app.*.
COPY connector/app/__init__.py ./app/__init__.py
COPY connector/app/actions.py ./app/actions.py
COPY connector/app/messages.py ./app/messages.py
COPY connector/app/audit_redact.py ./app/audit_redact.py
COPY connector/app/alert_privacy.py ./app/alert_privacy.py
COPY connector/app/audit.py ./app/audit.py
COPY connector/app/budget.py ./app/budget.py
COPY connector/app/spend.py ./app/spend.py
COPY connector/app/caps.py ./app/caps.py
COPY connector/app/causal.py ./app/causal.py
COPY connector/app/metering.py ./app/metering.py
COPY connector/app/skills.py ./app/skills.py
COPY connector/app/milestones.py ./app/milestones.py
COPY connector/app/skill_git_import.py ./app/skill_git_import.py
COPY connector/app/skill_templates ./app/skill_templates
COPY connector/app/store ./app/store
COPY connector/app/policy.py ./app/policy.py
COPY connector/app/actor.py ./app/actor.py
COPY connector/app/tool_permissions.py ./app/tool_permissions.py
COPY db/migrations /opt/cinipal/migrations
COPY docs/product/retention-statement.md ./docs/product/retention-statement.md
COPY kb ./kb
COPY analytics ./analytics
COPY api ./api
COPY common ./common
COPY connectors ./connectors
COPY gateway ./gateway
COPY secrets_store ./secrets_store
COPY tools ./tools
COPY control/*.py ./control/
COPY control/api ./control/api
COPY control/policy ./control/policy
COPY control/connectors ./control/connectors
COPY control/ingest ./control/ingest
COPY --from=web-build /web/dist ./control/web/dist
COPY --from=query-parser /usr/local/bin/node /usr/local/bin/node
COPY --from=query-parser /parser/node_modules /opt/query-parser/node_modules
ENV PYTHONUNBUFFERED=1 NODE_PATH=/opt/query-parser/node_modules
USER 1000:1000
EXPOSE 3100
CMD ["python", "-m", "control.main"]
