FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080

WORKDIR /app

COPY pyproject.toml README.md ./
COPY chat ./chat
RUN pip install . && useradd --create-home --uid 10001 app

USER app
EXPOSE 8080

# Cloud Run terminates TLS and sets X-Forwarded-*; the Twilio signature check reads those headers itself.
CMD ["sh", "-c", "exec uvicorn chat.app:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
