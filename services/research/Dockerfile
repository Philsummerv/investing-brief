FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY research ./research
RUN pip install .

RUN useradd --create-home --uid 10001 app
USER app

# Cloud Run Jobs override the args per schedule, e.g. ["--stage", "deliver"].
ENTRYPOINT ["python", "-m", "research.run"]
CMD ["--stage", "all"]
