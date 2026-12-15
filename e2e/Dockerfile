# Test runner for the Cinipal happy path and preflight checks.
FROM python:3.12-slim

# SSH client for the deploy tests (docs/night-plan.md, D1).
RUN apt-get update \
 && apt-get install -y --no-install-recommends openssh-client \
 && rm -rf /var/lib/apt/lists/*

# Docker CLI only (no daemon). The host Docker socket is mounted in compose.yml.
COPY --from=docker:27.3.1-cli /usr/local/bin/docker /usr/local/bin/docker

# No bytecode files: the test lock (lib/lock.py) stops on any __pycache__ or .pyc.
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /app/e2e
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

ENTRYPOINT ["python", "-u"]
CMD ["happy_path.py", "--agent", "replay", "--click", "inject"]
