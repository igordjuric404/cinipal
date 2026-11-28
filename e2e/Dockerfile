# Test runner for the Nucipal happy path and preflight checks.
FROM python:3.12-slim

# Docker CLI only (no daemon). The host Docker socket is mounted in compose.yml.
COPY --from=docker:27.3.1-cli /usr/local/bin/docker /usr/local/bin/docker

WORKDIR /app/e2e
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

ENTRYPOINT ["python", "-u"]
CMD ["happy_path.py", "--agent", "replay", "--click", "inject"]
