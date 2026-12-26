# Stage 1: Build
FROM python:3.15-slim-bookworm AS build

WORKDIR /root/userbot

RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        gcc build-essential libcairo2-dev pkg-config && \
    rm -rf /var/lib/apt/lists/*

RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --upgrade pip==26.2.2

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -r requirements.txt

# Stage 2: Run
FROM python:3.15-slim-bookworm

LABEL org.opencontainers.image.source https://github.com/athphane/userbot
LABEL org.opencontainers.image.description "Telegram Userbot Container Image"
LABEL org.opencontainers.image.licenses GPL-3.0

WORKDIR /root/userbot

# yt-dlp uses Deno for YouTube challenges and FFmpeg to merge audio/video.
RUN apt-get update && \
    apt-get install -y ffmpeg libcairo2 --no-install-recommends && \
    rm -rf /var/lib/apt/lists/*
COPY --from=denoland/deno:bin-2.9.8 /deno /usr/local/bin/deno
RUN deno --version

# COPY merges directories, so remove base packages to avoid retaining older
# distribution metadata and modules alongside the patched build packages.
RUN rm -rf /usr/local/lib/python3.15/site-packages

COPY --from=build /usr/local /usr/local

# Copy the application last so source edits reuse the dependency layers.
COPY . .

ARG USERBOT_REVISION
ENV USERBOT_REVISION=$USERBOT_REVISION
LABEL org.opencontainers.image.revision=$USERBOT_REVISION

CMD python -m userbot
