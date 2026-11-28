# Agent image: headless Claude Code for one incident turn.
# Build context: the repo root (so kb/ can be copied).
FROM python:3.12-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates curl jq coreutils \
 && rm -rf /var/lib/apt/lists/*

# Non-root user. /state is the per-incident volume; it must belong to this user.
RUN useradd --create-home --uid 10001 --shell /bin/bash agent \
 && mkdir -p /state/claude \
 && chown -R agent:agent /state

# Install the Claude Code CLI as the non-root user (native installer -> ~/.local/bin).
USER agent
ENV PATH=/home/agent/.local/bin:$PATH \
    DISABLE_AUTOUPDATER=1
RUN curl -fsSL https://claude.ai/install.sh | bash \
 && claude --version

# App files, read-only for the agent user.
USER root
COPY kb/ /kb/
COPY agent/bin/nucipal-agent agent/bin/nucipal-logs agent/bin/nucipal-metrics /usr/local/bin/
COPY agent/prompt-investigate.md agent/prompt-verify.md agent/schema-investigate.json agent/schema-verify.json /opt/nucipal/
COPY agent/fixtures/ /opt/nucipal/fixtures/
RUN chmod 755 /usr/local/bin/nucipal-agent /usr/local/bin/nucipal-logs /usr/local/bin/nucipal-metrics \
 && chmod -R a+rX,go-w /kb /opt/nucipal

ENV CLAUDE_CONFIG_DIR=/state/claude
USER agent
WORKDIR /kb
ENTRYPOINT ["/usr/local/bin/nucipal-agent"]
