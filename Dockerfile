FROM node:24-bookworm-slim AS frontend-build

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/public ./public
COPY frontend/src ./src
RUN npm run build

FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY backend/requirements.txt ./
RUN test -s /etc/ssl/certs/ca-certificates.crt \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 skillion \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin skillion
COPY backend/app ./app
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/question_bank ./question_bank
COPY backend/recruitment_bank ./recruitment_bank
COPY backend/intelligence_bank ./intelligence_bank
COPY deploy/render/entrypoint.py ./render_entrypoint.py
COPY --from=frontend-build /build/dist ./static

USER 10001:10001
EXPOSE 10000
CMD ["sh", "-c", "exec python -m uvicorn --factory render_entrypoint:create_app --host 0.0.0.0 --port \"${PORT:-10000}\" --workers 1 --no-proxy-headers --no-access-log --no-server-header --limit-concurrency 32 --timeout-graceful-shutdown 20"]
