# The app as one container: the React app (web/) built to static files, served by the Python API (src/projectmodel/api).
# Locally: docker compose up (docker-compose.yml). On GCP: Cloud Build builds this and Cloud Run runs it (infra/).

# 1. the React app
FROM node:22.23-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2. the Python API, with the built app in web/dist
FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.8 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project
COPY . .
RUN uv sync --frozen
COPY --from=web /web/dist web/dist
# Cloud Run sets PORT. One worker: the stores and the agent's caches live in the process.
CMD ["sh", "-c", "exec uv run --no-sync uvicorn projectmodel.api.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
