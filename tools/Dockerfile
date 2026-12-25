FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY tools/requirements.txt /req/tools.txt
RUN pip install --no-cache-dir -r /req/tools.txt

COPY common/ /app/common/
COPY tools/ /app/tools/
COPY connectors/ /app/connectors/
COPY secrets_store/ /app/secrets_store/
COPY gateway/ /app/gateway/
COPY connector/ /app/connector/
COPY db/ /app/db/

ENV PYTHONPATH=/app
EXPOSE 8075
CMD ["python", "-m", "tools.mcp_app"]
