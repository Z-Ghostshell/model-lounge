FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.10.10 /uv /usr/local/bin/uv

WORKDIR /app

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock README.md ./
COPY model_lounge_app ./model_lounge_app
COPY alembic.ini ./
COPY alembic ./alembic
COPY examples ./examples

RUN uv sync --frozen --no-dev

EXPOSE 8031

ENTRYPOINT ["model-lounge"]
CMD ["server", "start", "--host", "0.0.0.0", "--port", "8031"]
