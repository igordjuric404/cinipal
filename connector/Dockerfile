# Only the agent runner uses the engine CLI. The connector talks to the runner over a private socket.
FROM docker:27.3.1-cli@sha256:328eb399a065780c2cebe9224de003aa14084cf69efae882ac27430f921819b7 AS dockercli

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
COPY --from=dockercli /usr/local/bin/docker /usr/local/libexec/cinipal-docker
RUN printf '#!/bin/sh\nexec python -m app.agent_runner "$@"\n' > /usr/local/bin/docker \
 && chmod 755 /usr/local/bin/docker
WORKDIR /srv
COPY connector/requirements.txt .
COPY requirements-runtime.lock /req/runtime.lock
RUN pip install --no-cache-dir -c /req/runtime.lock -r requirements.txt
COPY connector/app ./app
COPY api ./api
COPY common ./common
COPY gateway ./gateway
COPY secrets_store ./secrets_store
COPY tools ./tools
COPY connectors ./connectors
COPY control/__init__.py ./control/__init__.py
COPY control/jobs ./control/jobs
COPY control/ingest ./control/ingest
COPY control/connectors ./control/connectors
COPY control/policy ./control/policy
COPY db/migrations /opt/cinipal/migrations
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/srv
EXPOSE 8070
CMD ["python", "-m", "app.main"]
