# syntax=docker/dockerfile:1
# Build context: the repository root (the workspace lock file lives there).
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS builder
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
COPY services/wallet/pyproject.toml services/wallet/
RUN uv sync --frozen --no-dev --package wallet-service --no-install-workspace
COPY services/wallet/src services/wallet/src
RUN uv sync --frozen --no-dev --package wallet-service --no-editable

FROM python:3.13-slim-bookworm
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY services/wallet/alembic.ini ./
COPY services/wallet/migrations ./migrations
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
CMD ["uvicorn", "wallet.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
