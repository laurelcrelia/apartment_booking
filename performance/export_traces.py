"""Save recent Jaeger traces to a file: python export_traces.py JAEGER_URL FILE SECONDS"""
import json
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import urlopen

jaeger, path, seconds = sys.argv[1:]
now = datetime.now(timezone.utc)
resource_spans = []
for service in ("apartments", "bookings"):
    query = urlencode({
        "query.service_name": service,
        "query.num_traces": 1000,
        "query.start_time_min": (now - timedelta(seconds=int(seconds))).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "query.start_time_max": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    with urlopen(f"{jaeger}/api/v3/traces?{query}", timeout=60) as res:
        resource_spans += json.load(res)["result"]["resourceSpans"]

with open(path, "w") as f:
    json.dump(resource_spans, f)
print(f"saved {len(resource_spans)} groups of spans to {path}")
