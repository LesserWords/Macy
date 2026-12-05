# Frontend build stage (compiled to static assets; zero Node.js in final runtime)
FROM node:22-alpine AS web-builder
WORKDIR /web
COPY web/package.json web/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY web ./
RUN npm run build

# Python build stage
FROM python:3.12-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra ui --no-install-project

COPY engine ./engine
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra ui

# Final runtime image (shared by app and worker)
FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

RUN groupadd --gid 10001 appuser && \
    useradd --uid 10001 --gid appuser --home-dir /app --no-create-home --shell /usr/sbin/nologin appuser && \
    mkdir -p /data && chown appuser:appuser /data

WORKDIR /app

COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv
COPY --from=web-builder --chown=appuser:appuser /web/dist ./web/dist
COPY --chown=appuser:appuser engine ./engine
# Startup migrations (AUTO_MIGRATE, H1-04) read db/migrations.
COPY --chown=appuser:appuser db/migrations ./db/migrations
COPY --chown=appuser:appuser app.py ./app.py
COPY --chown=appuser:appuser .streamlit ./.streamlit
COPY --chown=appuser:appuser fixtures ./fixtures
COPY --chown=appuser:appuser locales ./locales
COPY --chown=appuser:appuser packs ./packs
COPY --chown=appuser:appuser prompts ./prompts

USER appuser

EXPOSE 8501

CMD ["python", "-m", "engine"]
