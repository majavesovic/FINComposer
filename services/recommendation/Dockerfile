# Build kontekst je koren repozitorijuma (zbog zajednicke biblioteke shared/):
#   docker build -f services/recommendation/Dockerfile -t fincomposer-recommendation .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY shared /tmp/shared
COPY services/recommendation/requirements.txt /app/requirements.txt
RUN pip install /tmp/shared -r /app/requirements.txt && rm -rf /tmp/shared

COPY services/recommendation/app /app/app
RUN useradd --uid 1000 --create-home app && mkdir -p /data/audio && chown -R app:app /app /data
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
