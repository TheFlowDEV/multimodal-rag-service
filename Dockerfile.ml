FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY src ./src

ENV FASTEMBED_CACHE_PATH=/cache/fastembed
EXPOSE 8001

CMD ["uv", "run", "--no-sync", "litestar", "--app", "src.ml_service.app:app", "run", "--host", "0.0.0.0", "--port", "8001"]
