FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies come only from the hash-locked file (scripts/lock_python_deps.sh): a changed or unexpected
# package fails the build. The service itself is then installed without resolving anything else.
COPY requirements.lock ./
RUN pip install --require-hashes --no-deps -r requirements.lock

COPY pyproject.toml README.md ./
COPY research ./research
RUN pip install --no-deps --no-build-isolation . && pip check

RUN useradd --create-home --uid 10001 app
USER app

# Cloud Run Jobs override the args per schedule, e.g. ["--stage", "deliver"].
ENTRYPOINT ["python", "-m", "research.run"]
CMD ["--stage", "all"]
