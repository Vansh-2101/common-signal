FROM node:22-bookworm-slim AS dashboard
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SYNTHETICWORLD_STATIC=/app/frontend/dist
WORKDIR /app
COPY pyproject.toml ./
COPY syntheticworld/ ./syntheticworld/
RUN pip install --no-cache-dir .
COPY --from=dashboard /build/frontend/dist ./frontend/dist
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=4s --start-period=20s CMD ["python", "-c", "import os; from urllib.request import urlopen; urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/api/health', timeout=3).close()"]
CMD ["sh", "-c", "exec uvicorn syntheticworld.api:app --host 0.0.0.0 --port \"${PORT:-8000}\" --workers 1"]
