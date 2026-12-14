FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Europe/Vienna \
    FESCHTGSPORT_DB=/data/feschtgsport.db

WORKDIR /app
COPY pyproject.toml README.md ./
COPY feschtgsport ./feschtgsport
RUN pip install .

VOLUME /data
EXPOSE 8080
# docker-compose.yml runs this image twice: the daily collector and the web view.
CMD ["feschtgsport", "schedule", "--now"]
