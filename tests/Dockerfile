# Unit tests and lint (make test, make lint). The code is mounted read-only at /repo (tests/compose.yml).
# Same base image as the connector and the demo service.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends curl git jq && rm -rf /var/lib/apt/lists/*
COPY connector/requirements.txt /req/connector.txt
COPY control/requirements.txt /req/control.txt
COPY demo/requirements.txt /req/demo.txt
COPY tools/requirements.txt /req/tools.txt
COPY tests/requirements.txt /req/tests.txt
RUN pip install --no-cache-dir -r /req/connector.txt -r /req/control.txt -r /req/demo.txt -r /req/tools.txt -r /req/tests.txt
WORKDIR /repo
