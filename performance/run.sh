#!/bin/sh
# Runs the same load test with more and more users, each on an empty copy of the app.
set -e
cd "$(dirname "$0")/.."

# A separate copy of the app: own containers, data and ports.
export COMPOSE_PROJECT_NAME=perf APP_PORT=18000 RABBITMQ_UI_PORT=25672 JAEGER_UI_PORT=26686
export BOOKING_VOLUME=perf-bookings APARTMENTS_VOLUME=perf-apartments RABBITMQ_VOLUME=perf-rabbitmq
trap 'docker compose down -v' EXIT

seconds=${DURATION:-20}
mkdir -p performance/results
docker compose down -v
docker compose up -d --wait

for users in ${USERS:-10 20 50 100}; do
  .venv/bin/locust -f performance/locustfile.py --headless --host http://localhost:18000 \
    --users "$users" --spawn-rate "$((users / 5))" --run-time "${seconds}s" \
    --csv "performance/results/$users" --html "performance/results/$users.html" \
    || echo "$users users: some requests failed"
  sleep 6  # spans are sent in batches
  .venv/bin/python performance/export_traces.py http://localhost:26686 \
    "performance/results/${users}_traces.json" "$((seconds + 8))"
done
