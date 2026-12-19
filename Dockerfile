FROM python:3.11-slim
WORKDIR /srv
# Text shaping for the free-guide PDFs (WeasyPrint: Pango + HarfBuzz, needed for Hindi and other Indian scripts).
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 \
    libharfbuzz-subset0 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY skill skill
COPY shared shared
COPY video video
ENV SKILL_DIR=skill/clinical-assist
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
