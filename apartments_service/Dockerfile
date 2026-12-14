# Image of the apartments service: its API (default command) and its worker.
# Build from the repository root, so the shared common/ package is in the context:
#
#   docker build -f apartments_service/Dockerfile .
ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APARTMENTS_DB=/data/apartments.db

WORKDIR /app

RUN useradd --create-home --uid 1000 app \
    && mkdir /data \
    && chown app:app /data

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY common/ ./common/
COPY apartments_service/ ./apartments_service/

USER app
VOLUME ["/data"]
EXPOSE 8000
# Several workers are safe: every write runs in its own SQLite transaction.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", \
     "--access-logfile", "-", "apartments_service.app:create_app()"]
