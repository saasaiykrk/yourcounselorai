# AI Reel Studio worker (python -m video.reel.worker). Build from the repo root:
#   docker build -f video/Dockerfile -t reel-worker .
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt req/app.txt
COPY video/requirements.txt req/video.txt
RUN pip install --no-cache-dir -r req/app.txt -r req/video.txt
# Download the free Whisper model at build time, so no reel waits for it (and no download at run time).
# Pinned to the exact files we tested (see WHISPER_REVISIONS in video/reel/transcribe.py; docs/DEPENDENCIES.md).
ARG WHISPER_MODEL=small
ARG WHISPER_REVISION=536b0662742c02347bc0e980a01041f333bce120
ENV REEL_WHISPER_MODEL=${WHISPER_MODEL} REEL_WHISPER_REVISION=${WHISPER_REVISION} HF_HOME=/srv/models
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('${WHISPER_MODEL}', compute_type='int8', revision='${WHISPER_REVISION}')"
COPY app app
COPY skill skill
COPY shared shared
COPY video video
CMD ["python", "-m", "video.reel.worker"]
