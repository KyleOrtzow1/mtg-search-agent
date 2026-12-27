# syntax=docker/dockerfile:1

# --- base ---
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
WORKDIR /app
# Put the virtualenv outside /app so it survives the dev volume mount
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# --- dev ---
FROM base AS dev
COPY pyproject.toml ./
# uv sync without --frozen so it works before uv.lock is committed
RUN uv sync
COPY . .
RUN chmod +x /app/entrypoint.sh
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# --- prod ---
FROM base AS prod
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .
RUN chmod +x /app/entrypoint.sh
# Run without root. A new volume mounted on either card folder takes over its owner.
RUN useradd --system --uid 10001 --no-create-home app \
    && mkdir -p /var/lib/mtg-cards data/cards \
    && chown app /var/lib/mtg-cards data data/cards
USER app
ENTRYPOINT ["/app/entrypoint.sh"]
# Search cancellation/reconnect state is process-local until distributed coordination exists.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--ws-max-size", "65536"]
