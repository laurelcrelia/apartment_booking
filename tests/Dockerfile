# Test image: both services, the CLI and devstack, to run the unit tests.
# Never deployed. Build from the repository root:
#
#   docker build -f tests/Dockerfile .
ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN useradd --create-home --uid 1000 app

COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements-dev.txt

COPY booking.py ./
COPY common/ ./common/
COPY apartments_service/ ./apartments_service/
COPY bookings_service/ ./bookings_service/
COPY booking_cli/ ./booking_cli/
COPY tests/ ./tests/
# Tests run the whole app with devstack, including the static frontend.
COPY devstack/ ./devstack/
COPY frontend/ ./frontend/

USER app
ENTRYPOINT ["python", "-m", "unittest"]
CMD ["-v"]
