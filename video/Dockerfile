# AI Reel Studio worker (python -m video.reel.worker). Build from the repo root:
#   docker build -f video/Dockerfile -t reel-worker .
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt req/app.txt
COPY video/requirements.txt req/video.txt
RUN pip install --no-cache-dir -r req/app.txt -r req/video.txt
# Download the free Whisper model at build time, so no reel waits for it (and no download at run time).
ARG WHISPER_MODEL=small
ENV REEL_WHISPER_MODEL=${WHISPER_MODEL} HF_HOME=/srv/models
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('${WHISPER_MODEL}', compute_type='int8')"
COPY app app
COPY skill skill
COPY shared shared
COPY video video
CMD ["python", "-m", "video.reel.worker"]
