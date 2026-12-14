"""Check that Jaeger has a trace following one request across the services.

    python3 scripts/check_traces.py http://localhost:16686 bookings apartments-worker

Looks for a recent trace of the first service that contains spans from all
the others (e.g. a booking created in `bookings`, whose event the
`apartments-worker` processed). Waits up to 30 seconds, since spans are sent
in batches. Exit code 0 if found, 1 if not.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode


def _timestamp(t: datetime) -> str:
    return t.isoformat().replace("+00:00", "Z")


def trace_services(jaeger: str, service: str) -> list[set[str]]:
    """The set of services in each trace of service from the last hour (Jaeger API v3)."""
    now = datetime.now(timezone.utc)
    query = urlencode({"query.service_name": service, "query.num_traces": 50,
                       "query.start_time_min": _timestamp(now - timedelta(hours=1)),
                       "query.start_time_max": _timestamp(now)})
    with urllib.request.urlopen(f"{jaeger}/api/v3/traces?{query}", timeout=5) as res:
        result = json.load(res).get("result", {})
    traces: dict[str, set[str]] = {}
    for resource_spans in result.get("resourceSpans", []):  # OTLP JSON: spans grouped by service
        name = next(a["value"]["stringValue"] for a in resource_spans["resource"]["attributes"]
                    if a["key"] == "service.name")
        for scope_spans in resource_spans["scopeSpans"]:
            for span in scope_spans["spans"]:
                traces.setdefault(span["traceId"], set()).add(name)
    return list(traces.values())


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    jaeger, services = argv[0].rstrip("/"), set(argv[1:])
    seen: list[set[str]] = []
    for _ in range(30):
        try:
            seen = trace_services(jaeger, argv[1])
        except OSError as e:  # not up yet, or no traces of the service yet (404)
            print(f"no traces from Jaeger yet: {e}")
        if any(services <= found for found in seen):
            print(f"found a trace across {', '.join(sorted(services))}")
            return 0
        time.sleep(1)
    print(f"no trace across {', '.join(sorted(services))}; traces seen: {seen}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
