# Build from the repository root:  docker build -f server/Dockerfile .

# 1. The web app
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2. The server, serving the API, the web app and sites on their own domains
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PAGES_DATA_DIR=/data \
    PAGES_WEB_DIR=/app/web \
    PAGES_COMPONENTS_DIR=/app/core-sections \
    PAGES_LIBRARIES_DIR=/app/core-libraries \
    PAGES_STARTERS_DIR=/app/starter-templates

LABEL org.opencontainers.image.title="StudioApps Pages" \
      org.opencontainers.image.description="Simple, elegant websites from templates and sections" \
      org.opencontainers.image.source="https://github.com/studioappsorg/publish_studio" \
      org.opencontainers.image.licenses="MIT"

RUN useradd --system --uid 10001 --home-dir /app pages
WORKDIR /app

COPY server/pyproject.toml server/README.md ./server/
COPY server/studioapps/pages ./server/studioapps/pages
RUN pip install --no-cache-dir ./server && rm -rf ./server && mkdir -p /data && chown pages /data
COPY core-sections ./core-sections
COPY core-libraries ./core-libraries
COPY starter-templates ./starter-templates
COPY --from=web /web/dist ./web

USER pages
VOLUME ["/data"]
EXPOSE 8080

# /_studio/health answers on its own and behind StudioHub alike.
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/_studio/health')"

CMD ["pages", "serve", "--host", "0.0.0.0", "--port", "8080"]
