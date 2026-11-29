# Agent image: headless Claude Code for one incident turn.
# Build context: the repo root. The knowledge base is not baked in (it is the volume nucipal-kb).
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates curl jq coreutils \
 && rm -rf /var/lib/apt/lists/*

# Non-root user. /state is the per-incident volume; it must belong to this user.
RUN useradd --create-home --uid 10001 --shell /bin/bash agent \
 && mkdir -p /state/claude \
 && chown -R agent:agent /state

# Install the Claude Code CLI as the non-root user (native installer -> ~/.local/bin).
# Pinned: the version that passed all tests. The build stops if another version lands.
ARG CLAUDE_CODE_VERSION=2.1.332
USER agent
ENV PATH=/home/agent/.local/bin:$PATH \
    DISABLE_AUTOUPDATER=1
RUN curl -fsSL https://claude.ai/install.sh | bash -s "$CLAUDE_CODE_VERSION" \
 && claude --version \
 && claude --version | grep -q "^$CLAUDE_CODE_VERSION "

# App files, read-only for the agent user.
# /kb stays empty in the image: the connector mounts the volume nucipal-kb there, read-only.
USER root
RUN mkdir -p /kb
COPY agent/bin/nucipal-agent agent/bin/nucipal-logs agent/bin/nucipal-metrics /usr/local/bin/
COPY agent/prompt-*.md agent/schema-*.json /opt/nucipal/
COPY agent/fixtures/ /opt/nucipal/fixtures/
RUN chmod 755 /usr/local/bin/nucipal-agent /usr/local/bin/nucipal-logs /usr/local/bin/nucipal-metrics \
 && chmod -R a+rX,go-w /kb /opt/nucipal

ENV CLAUDE_CONFIG_DIR=/state/claude
USER agent
WORKDIR /kb
ENTRYPOINT ["/usr/local/bin/nucipal-agent"]
