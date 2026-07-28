FROM ghcr.io/astral-sh/uv:0.11.32 AS uv

FROM python:3.12-slim-bookworm AS base

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl --fail --silent --show-error \
        -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
        https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && apt-get purge -y --auto-remove curl \
    && rm -rf /var/lib/apt/lists/*

FROM base AS dependency-builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock README.md ./

FROM dependency-builder AS runtime-builder

RUN UV_PROJECT_ENVIRONMENT=/opt/venv \
    uv sync --frozen --no-dev --no-install-project
COPY . .

FROM dependency-builder AS development-builder

RUN UV_PROJECT_ENVIRONMENT=/opt/dev-venv \
    uv sync --frozen --all-extras --no-install-project
COPY . .

FROM base AS development

ENV PATH="/opt/dev-venv/bin:$PATH"

COPY --from=development-builder /opt/dev-venv /opt/dev-venv
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /backups \
    && chown appuser:appuser /backups
COPY --from=development-builder --chown=appuser:appuser /app /app

USER appuser

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS runtime

COPY --from=runtime-builder /opt/venv /opt/venv
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /backups \
    && chown appuser:appuser /backups
COPY --from=runtime-builder --chown=appuser:appuser /app/app /app/app
COPY --from=runtime-builder --chown=appuser:appuser /app/alembic /app/alembic
COPY --from=runtime-builder --chown=appuser:appuser /app/scripts /app/scripts
COPY --from=runtime-builder --chown=appuser:appuser /app/alembic.ini /app/alembic.ini

USER appuser

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
