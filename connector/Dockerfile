# The Docker CLI binary only. The connector talks to the host daemon
# through the mounted socket /var/run/docker.sock.
FROM docker:27.3.1-cli@sha256:328eb399a065780c2cebe9224de003aa14084cf69efae882ac27430f921819b7 AS dockercli

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
WORKDIR /srv
COPY connector/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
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
EXPOSE 8070
# Runs as root so it can use the Docker socket. Demo only.
CMD ["python", "-m", "app.main"]
