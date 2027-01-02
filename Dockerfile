# syntax=docker/dockerfile:1.7
# ==============================================================================
# Multi-stage production Dockerfile — Guardião de Contratos PMOC (ClimaForte)
# Compatível com ARM64 (Apple M4 / Oracle Ampere A1.Flex) e AMD64 (x86_64)
# ==============================================================================

# ------------------------------------------------------------------------------
# Stage 1: Build do Frontend (React + Vite + Tailwind CSS)
# ------------------------------------------------------------------------------
FROM node:20-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package*.json ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY frontend/ ./
RUN npm run build

# ------------------------------------------------------------------------------
# Stage 2: Runtime Python 3.12 (FastAPI + Uvicorn servindo API + SPA estático)
# ------------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app:/app/backend \
    DB_PATH=/app/data/db/guardiao_pmoc.db \
    PORT=8000

WORKDIR /app

# Usuário não-root dedicado para execução segura em produção
RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin appuser

# Instala dependências Python primeiro para melhor aproveitamento de cache
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Copia núcleo FDE (src/), código backend, amostras de dados e build estático do frontend
COPY src/ /app/src/
COPY backend/ /app/backend/
COPY data/samples/ /app/data/samples/
COPY data/synthetic/ /app/data/synthetic/
COPY --from=frontend-builder /frontend/dist /app/frontend/dist

# Diretório gravável para o banco SQLite (montado em volume no docker-compose)
RUN mkdir -p /app/data/db \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
