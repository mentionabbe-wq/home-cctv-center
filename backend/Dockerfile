# Backend HOME CCTV CENTER (FastAPI)
# Build context = root repo (agar folder database/migrations ikut masuk image).
#   docker compose build backend

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg (ffprobe) dipakai uji kompatibilitas kamera (probe RTSP) di Fase 2.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY backend/app ./app
COPY database/migrations ./database/migrations
# Template config Frigate + skrip penyiapan folder (dipakai service "init"
# pada instalasi CasaOS yang tidak memiliki salinan repo di server).
COPY frigate/config.yml ./frigate-template/config.yml
COPY backend/docker/init-dirs.sh /usr/local/bin/init-dirs.sh
RUN chmod 755 /usr/local/bin/init-dirs.sh

# Jalankan sebagai user non-root UID 1000. Service frigate-init men-chown
# folder data backend ke UID ini sebelum backend start.
RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin cctv
USER cctv

ENV MIGRATIONS_DIR=/app/database/migrations

EXPOSE 8000

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
