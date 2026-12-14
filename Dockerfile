# syntax=docker/dockerfile:1

# The web client: plain files, the same for every architecture.
FROM --platform=$BUILDPLATFORM node:26-alpine AS client
WORKDIR /src/client
COPY client/package.json client/package-lock.json client/.npmrc ./
RUN npm ci
COPY client/ ./
RUN npm run build -- --outDir /dist

FROM python:3.14-slim

LABEL org.opencontainers.image.title="Feschtgsport" \
      org.opencontainers.image.description="Leaflets, offers and price history of Austrian supermarkets" \
      org.opencontainers.image.source="https://github.com/Tunefish92/feschtgsport" \
      org.opencontainers.image.licenses="MIT" \
      net.unraid.docker.webui="http://[IP]:[PORT:8080]/"

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY feschtgsport/ feschtgsport/
COPY --from=client /dist/ feschtgsport/web/dist/
RUN pip install --no-cache-dir . && rm -rf /app/* && mkdir -p /data
COPY docker-entrypoint.sh /usr/local/bin/
# Strip CR in case the script was checked out with Windows line endings.
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh && chmod 755 /usr/local/bin/docker-entrypoint.sh

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Europe/Vienna \
    FESCHTGSPORT_DB=/data/feschtgsport.db \
    FESCHTGSPORT_PORT=8080 \
    PUID=1000 \
    PGID=1000

VOLUME /data
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os, urllib.request as r; r.urlopen(f'http://127.0.0.1:{os.environ[\"FESCHTGSPORT_PORT\"]}/api/health', timeout=4)"

# Starts as root only long enough to give /data to PUID:PGID. Any command of the program works,
# e.g. `docker exec -u 1000 feschtgsport feschtgsport status`.
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["serve"]
