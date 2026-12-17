# offdesk on your own server: `offdesk serve` behind a reverse proxy. Guide: docs/self-hosting.md
FROM python:3.13-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /bin/uv
# Claude Code, the agent behind the chat and the transcript analysis. Pin or raise with --build-arg.
ARG CLAUDE_VERSION=2.1.348
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
 && curl -fsSL https://claude.ai/install.sh | bash -s "$CLAUDE_VERSION" \
 && cp -L /root/.local/bin/claude /usr/local/bin/claude && chmod 755 /usr/local/bin/claude
WORKDIR /app
COPY pyproject.toml uv.lock VERSION README.md LICENSE NOTICE ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

FROM python:3.13-slim-bookworm
# ffmpeg only adds the length to recordings, so players can seek: --build-arg WITH_FFMPEG=1
ARG WITH_FFMPEG=0
RUN if [ "$WITH_FFMPEG" = 1 ]; then apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*; fi \
 && useradd --uid 10001 --no-create-home --home-dir /data/home --shell /usr/sbin/nologin offdesk \
 && printf '#!/bin/sh\nexec python -m offdesk.cli "$@"\n' > /usr/local/bin/offdesk && chmod 755 /usr/local/bin/offdesk \
 && install -d -o offdesk -g offdesk -m 700 /data /data/home /data/clients
COPY --from=build /usr/local/bin/claude /usr/local/bin/claude
COPY --from=build /app/.venv /app/.venv
WORKDIR /app
COPY pyproject.toml VERSION LICENSE NOTICE AGENTS.md ./
COPY offdesk ./offdesk
COPY tools ./tools
COPY guidelines ./guidelines
COPY skills ./skills
COPY templates ./templates
COPY assets/logo ./assets/logo
COPY assets/toruai-logo.svg ./assets/
COPY examples ./examples
# The code stays owned by root: the server and its agent can write only to /data.
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HOME=/data/home DISABLE_AUTOUPDATER=1 OFFDESK_CLIENTS=/data/clients OFFDESK_HOST=0.0.0.0 OFFDESK_PORT=8470
USER 10001
VOLUME /data
EXPOSE 8470
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/healthz' % os.environ['OFFDESK_PORT'], timeout=4)"]
ENTRYPOINT ["offdesk"]
CMD ["serve"]
