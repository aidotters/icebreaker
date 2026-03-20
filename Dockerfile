FROM python:3.13-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.10.12 /uv /uvx /bin/

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-install-project

COPY scripts/ scripts/

CMD ["sh", "-c", "uv run python scripts/init_dynamodb.py && exec uv run uvicorn src.api.v1.main:app --host 0.0.0.0 --port 8000 --reload"]
