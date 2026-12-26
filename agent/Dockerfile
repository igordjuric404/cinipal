# Agent image: headless Claude Code for one incident turn.
# Build context: the repo root. The knowledge base is not baked in (it is the volume cinipal-kb).
FROM node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS codex
RUN npm install --prefix /opt/codex --no-audit --no-fund @openai/codex@0.180.0

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
COPY --from=codex /usr/local/bin/node /usr/local/bin/node
COPY --from=codex /opt/codex /opt/codex
RUN ln -s /opt/codex/node_modules/.bin/codex /usr/local/bin/codex && codex --version

RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates curl jq coreutils \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir jsonschema==4.23.0

# Non-root user. /state is the per-incident volume; it must belong to this user.
RUN useradd --create-home --uid 10001 --shell /bin/bash agent \
 && mkdir -p /state/claude /state/cursor /home/agent/.cursor \
 && chown -R agent:agent /state /home/agent/.cursor

# Install the Claude Code CLI and Cursor CLI as the non-root user (~/.local/bin).
# Both versions are pinned; the build stops if verification fails.
ARG CLAUDE_CODE_VERSION=2.1.332
ARG CURSOR_CLI_VERSION=2026.12.23-045d656
USER agent
ENV PATH=/home/agent/.local/bin:$PATH \
    DISABLE_AUTOUPDATER=1
RUN curl -fsSL https://claude.ai/install.sh | bash -s "$CLAUDE_CODE_VERSION" \
 && claude --version \
 && claude --version | grep -q "^$CLAUDE_CODE_VERSION "
RUN set -eu; \
    arch="$(uname -m)"; \
    case "$arch" in x86_64|amd64) arch=x64 ;; arm64|aarch64) arch=arm64 ;; *) exit 1 ;; esac; \
    vdir="/home/agent/.local/share/cursor-agent/versions/${CURSOR_CLI_VERSION}"; \
    mkdir -p "$vdir" /home/agent/.local/bin; \
    url="https://downloads.cursor.com/lab/${CURSOR_CLI_VERSION}/linux/${arch}/agent-cli-package.tar.gz"; \
    curl -fsSL "$url" -o /tmp/cursor-agent.tar.gz; \
    curl -fsSL "${url}.sha256" -o /tmp/cursor-agent.sha256; \
    echo "$(awk '{print $1}' /tmp/cursor-agent.sha256)  /tmp/cursor-agent.tar.gz" | sha256sum -c -; \
    tar -xzf /tmp/cursor-agent.tar.gz -C "$vdir" --strip-components=1; \
    ln -sf "$vdir/cursor-agent" /home/agent/.local/bin/cursor-agent; \
    rm -f /tmp/cursor-agent.tar.gz /tmp/cursor-agent.sha256; \
    cursor-agent --version

# App files, read-only for the agent user.
# /kb stays empty in the image: the connector mounts the volume cinipal-kb there, read-only.
USER root
RUN mkdir -p /kb
COPY agent/bin/cinipal-agent agent/bin/cinipal-logs agent/bin/cinipal-metrics agent/bin/cinipal-knowledge agent/bin/cinipal-cursor-validate /usr/local/bin/
COPY agent/prompt-*.md agent/schema-*.json agent/cursor-cli-config.json /opt/cinipal/
COPY agent/cursor-cli-config.json /home/agent/.cursor/cli-config.json
COPY agent/fixtures/ /opt/cinipal/fixtures/
RUN chmod 755 /usr/local/bin/cinipal-agent /usr/local/bin/cinipal-logs /usr/local/bin/cinipal-metrics /usr/local/bin/cinipal-knowledge /usr/local/bin/cinipal-cursor-validate \
 && chmod 444 /home/agent/.cursor/cli-config.json \
 && chmod -R a+rX,go-w /kb /opt/cinipal

ENV CLAUDE_CONFIG_DIR=/state/claude
USER agent
WORKDIR /kb
ENTRYPOINT ["/usr/local/bin/cinipal-agent"]
