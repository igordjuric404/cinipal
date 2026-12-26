FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS query-parser
WORKDIR /parser
COPY tools/package.json tools/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY tools/requirements.txt /req/tools.txt
COPY requirements-runtime.lock /req/runtime.lock
RUN pip install --no-cache-dir -c /req/runtime.lock -r /req/tools.txt

COPY common/ /app/common/
COPY tools/ /app/tools/
COPY connectors/ /app/connectors/
COPY secrets_store/ /app/secrets_store/
COPY gateway/ /app/gateway/
COPY connector/app/ /app/app/
COPY control/__init__.py /app/control/__init__.py
COPY control/policy/ /app/control/policy/
COPY db/ /app/db/
COPY --from=query-parser /usr/local/bin/node /usr/local/bin/node
COPY --from=query-parser /parser/node_modules /opt/query-parser/node_modules

ENV PYTHONPATH=/app NODE_PATH=/opt/query-parser/node_modules
EXPOSE 8075
CMD ["python", "-m", "tools.mcp_app"]
