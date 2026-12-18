# Build from the repository root:  docker build -f app/backend/Dockerfile -t cue-api .
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# The worker encodes results with ffmpeg.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/cue

# Third-party packages first, in a layer that only a change of the dependency lists rebuilds.
COPY pyproject.toml ./
COPY app/backend/pyproject.toml app/backend/pyproject.toml
RUN --mount=type=cache,target=/root/.cache/pip python -c "import tomllib; \
own = 'language-guided-drawing-inbetweening'; \
lists = [tomllib.load(open(f, 'rb'))['project']['dependencies'] for f in ('pyproject.toml', 'app/backend/pyproject.toml')]; \
print('\n'.join(d for deps in lists for d in deps if d != own))" > /tmp/requirements.txt \
    && pip install "setuptools>=69" -r /tmp/requirements.txt

# The API imports the motion plan schema and validator from the research package.
COPY README.md ./
COPY src ./src
COPY app/backend/cue_api app/backend/cue_api
COPY app/gpu app/gpu
COPY docs/architecture/database-and-diagrams-v2/database/migrations \
     docs/architecture/database-and-diagrams-v2/database/migrations
RUN pip install --no-build-isolation --no-deps -e . -e app/backend && pip check

RUN useradd --system --create-home cue && mkdir -p /var/lib/cue/media /var/lib/cue/outbox && chown -R cue /var/lib/cue
USER cue
ENV CUE_MEDIA_ROOT=/var/lib/cue/media CUE_MAIL_OUTBOX=/var/lib/cue/outbox
EXPOSE 8000
CMD ["uvicorn", "cue_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
