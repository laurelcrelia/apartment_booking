# Image of the command-line client. It only talks to the REST API, so it holds
# neither service. Build from the repository root:
#
#   docker build -f booking_cli/Dockerfile .
ARG PYTHON_VERSION=3.12
FROM python:${PYTHON_VERSION}-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN useradd --create-home --uid 1000 app

# No pip install: the client uses only the standard library.
COPY booking.py ./
COPY common/ ./common/
COPY booking_cli/ ./booking_cli/

USER app
ENTRYPOINT ["python", "booking.py"]
CMD ["--help"]
