# Build from the repository root:  docker build -f app/backend/Dockerfile -t cue-api .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# The worker encodes results with ffmpeg.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/cue

# The API imports the motion plan schema and validator from the research package.
COPY pyproject.toml README.md ./
COPY src ./src
COPY app/backend/pyproject.toml app/backend/pyproject.toml
COPY app/backend/cue_api app/backend/cue_api
COPY docs/architecture/database-and-diagrams-v2/database/migrations \
     docs/architecture/database-and-diagrams-v2/database/migrations
RUN pip install -e . -e app/backend

RUN useradd --system --create-home cue && mkdir -p /var/lib/cue/media && chown cue /var/lib/cue/media
USER cue
ENV CUE_MEDIA_ROOT=/var/lib/cue/media
EXPOSE 8000
CMD ["uvicorn", "cue_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
