# Checkpoint 8 – Quality assessment

**Project:** Apartment Booking  
**Assessment:** Observability, resilience, modularity and performance  
**Test date:** 14 December 2026  
**Scope:** Checkpoint 8 – Quality assessment

The assessment was performed locally using Docker Compose, the web application, HTTP requests through the NGINX gateway and Jaeger. The tests focus on the behaviour of the two microservices when they communicate, when a dependency becomes unavailable and when one service is redeployed independently.

## 1. Observability

The application uses OpenTelemetry and Jaeger to trace HTTP requests, SQLite operations and asynchronous events. Trace context is propagated through the outbox and RabbitMQ to the receiving worker. Jaeger is available at `http://localhost:16686`.

Two operations were tested through the web application.

| Measurement | Create booking | Delete apartment |
|---|---:|---:|
| HTTP status | 201 Created | 204 No Content |
| Backend HTTP request duration | 47.7 ms | 84.5 ms |
| Total distributed trace duration | 538 ms | 211 ms |
| Spans | 19 | 22 |
| Instrumented service components | 3 | 4 |

### 1.1. Create a booking

A booking was created for an existing apartment. The trace starts in `bookings`, includes its database operations, continues through `bookings-worker` when it publishes `booking.created`, and ends in `apartments-worker`, which processes the event and updates the local booking replica.

The HTTP response took 47.7 ms, while the complete trace took 538 ms. This shows that the HTTP operation completes before the asynchronous synchronisation finishes.

![Create booking distributed trace](screenshots/jaeger-booking-trace.png)

The SQL span details also show the receiving worker querying `bookings_replica`, recording the processed event in `processed_events` and committing the transaction.

### 1.2. Delete an apartment

An apartment without active bookings was created and then deleted. The trace includes a synchronous HTTP request from `apartments` to `bookings` to check for active reservations before deletion. The outgoing HTTP call took 7.9 ms, including the receiving service's request of 3.1 ms.

After deletion, `apartments-worker` published `apartment.deleted` and `bookings-worker` processed the event. This trace demonstrates both synchronous and asynchronous communication between the two services.

![Delete apartment distributed trace](screenshots/jaeger-delete-trace.png)

### 1.3. Assessment

Jaeger makes it possible to follow one operation across service boundaries and identify where time is spent. The browser and NGINX gateway are not directly instrumented, so the trace begins at the backend rather than at the browser. The timings above are observations of individual requests, not performance benchmarks. The performance assessment is in section 4.

## 2. Resilience

Three controlled outages were performed using Docker Compose. In each case, the affected containers were stopped, the remaining functionality was tested and the containers were restarted. Recovery was checked by repeating the affected operations.

### 2.1. Apartments service unavailable

```sh
docker compose stop apartments apartments-worker
```

The Apartments page became unavailable. A final retest of `GET /api/apartments` while the service was stopped returned HTTP `503 Service Temporarily Unavailable` with a JSON error response. The relevant terminal output was:

```text
HTTP/1.1 503 Service Temporarily Unavailable
Content-Type: application/json

{"error": {"code": "service_unavailable", "message": "The service is unavailable; try again later"}}
```

The Bookings page remained usable and displayed existing reservations with apartment IDs instead of names and prices. The application explained why apartment details were missing.

A new booking for apartment ID 3 was submitted directly to the Bookings API while the Apartments service was stopped:

| Field | Value |
|---|---|
| Booking ID | 5 |
| Guest | Resilience Test 1 |
| Check-in | 2031-04-01 |
| Check-out | 2031-04-03 |

The new reservation appeared in the Bookings page during the outage. Creating bookings through the normal form requires the list of apartments, but the API can still accept a booking for an apartment already known to the Bookings service.

![Bookings remain accessible during the Apartments outage](screenshots/resilience-booking-created-during-outage.png)

The stopped containers were then restarted:

```sh
docker compose start apartments apartments-worker
```

Apartment names and prices became available again.

![Booking details and prices restored after restarting Apartments](screenshots/resilience-apartments-recovery.png)

Searching for 1–3 April 2031 returned no available apartments, confirming that the booking created during the outage was reflected in the availability search.

![Availability after restarting Apartments](screenshots/resilience-availability-recovery.png)

### 2.2. Bookings service unavailable

```sh
docker compose stop bookings bookings-worker
```

The Apartments service remained available. Listing and searching apartments continued to work, and a new test apartment could be created. The Bookings page and booking-related operations were unavailable. The page displayed a service-unavailable message. The final UI screenshot confirms the message; the exact HTTP status of the direct Bookings endpoint in that final retest was not captured.

![Bookings page during the Bookings outage](screenshots/resilience-bookings-offline.png)

![Apartments listing remains available without booking counts](screenshots/resilience-apartments-working.png)

Deleting the test apartment was rejected because Apartments could not contact Bookings to check for active reservations. A separate API check during this experiment returned `503 Service Unavailable` for the deletion request. The user received a clear service-unavailable message. This prevents deletion when the required reservation check cannot be performed.

![Apartment details remain available](screenshots/resilience-apartment-details-working.png)

![Apartment deletion rejected during the outage](screenshots/resilience-deletion-rejected.png)

After restarting Bookings, the reservation list was available again and the test apartment could be deleted successfully.

```sh
docker compose start bookings bookings-worker
```

A subsequent request to `GET /api/bookings` returned `200 OK` with the three existing bookings intact.

![Apartment list after recovery and successful removal of the test apartment](screenshots/resilience-deletion-after-recovery.png)

### 2.3. RabbitMQ unavailable

```sh
docker compose stop rabbitmq
```

Both HTTP services remained healthy. The tested Bookings list and Apartments availability endpoints returned `200 OK`. Both workers were running but reported an unhealthy status while disconnected from RabbitMQ.

A booking was created for apartment ID 3 for 15–17 December 2026 (booking ID 8, guest `test`). The Bookings API returned the new active reservation, but the Apartments availability search still offered the apartment for the same dates. This demonstrates that the local replica can become temporarily outdated while events cannot be delivered.

![Booking creation confirmation during the RabbitMQ outage](screenshots/resilience-rabbitmq-booking-created.png)

The API output confirmed the discrepancy: `GET /api/bookings` returned active booking ID 8 for apartment ID 3, while `GET /api/apartments?from=2026-12-15&to=2026-12-17` returned apartment ID 3 with status `200 OK`.

![Availability search remains outdated during the RabbitMQ outage](screenshots/resilience-rabbitmq-stale-search.png)

RabbitMQ was restarted:

```sh
docker compose start rabbitmq
```

Repeating the same availability search in the web application returned no available apartments. The pending update was reflected in the Apartments service after communication recovered.

![Availability search after RabbitMQ recovery](screenshots/resilience-rabbitmq-recovery.png)

### 2.4. Results

| Stopped containers | Behaviour during outage | Behaviour after restart |
|---|---|---|
| `apartments`, `apartments-worker` | Existing bookings visible; new booking by known apartment ID accepted through the API; apartment requests unavailable. | Apartment details return and search excludes the dates booked during the outage. |
| `bookings`, `bookings-worker` | Apartments can be listed, searched and created; booking operations and apartment deletion are rejected. | Bookings are accessible and the test apartment can be deleted. |
| `rabbitmq` | Both APIs remain available; the new booking is stored, but availability search uses an outdated replica. | Availability search reflects the new booking. |

The results demonstrate graceful degradation and eventual consistency. The services can handle independent operations without the other service or broker being available. Operations requiring an up-to-date response from another service are rejected when that dependency is unavailable. The transactional outbox and event consumers allow pending changes to be synchronised after communication recovers.

## 3. Modularity

The project has separate service directories (`apartments_service/`, `bookings_service/`), Dockerfiles, images and databases (`apartments.db`, `bookings.db`). Apartments owns apartment data, while Bookings owns booking data. Neither service directly accesses the other's database. Each keeps a local replica of the data it needs, updated through events. These boundaries are also described in [the code review](code-review.md), sections 1, 3 and 5.

### 3.1. Independent deployment experiment

The Bookings service and its worker were rebuilt and recreated without rebuilding or restarting their dependencies:

```sh
docker compose up -d --build --no-deps --force-recreate bookings bookings-worker
```

In a second terminal, the Apartments endpoint was polled approximately once per second using PowerShell:

```powershell
for ($i = 1; $i -le 60; $i++) {
    curl.exe -s -o NUL -w "HTTP %{http_code}\n" http://localhost:8000/api/apartments
    Start-Sleep -Seconds 1
}
```

The container status before and after the deployment showed the following:

| Container | Uptime before | Uptime after |
|---|---:|---:|
| apartments | 24 min | 27 min |
| apartments-worker | 24 min | 27 min |
| bookings | 11 min | 9 sec |
| bookings-worker | 11 min | 3 sec |
| rabbitmq | 3 min | 6 min |
| nginx | About 1 hour | About 1 hour |
| jaeger | About 1 hour | About 1 hour |

![Container status before the independent deployment](screenshots/modularity-before.png)

![Container status immediately after deployment](screenshots/modularity-after.png)

The Apartments containers continued running, while the Bookings containers were recreated. The Bookings API container was healthy in the immediate post-deployment snapshot; its worker was still starting. All Apartments API responses visible in the monitoring screenshot returned `200 OK`. No interruption was observed in those samples; the screenshot does not capture all 60 iterations and cannot establish uninterrupted availability between samples.

![Apartments API monitoring during the Bookings deployment](screenshots/modularity-api-test.png)

### 3.2. Remaining dependencies

The services can be deployed independently, but are not completely independent. They share the `common/` package, `requirements.txt` and a CI pipeline. The booking-overlap rule is also implemented in both services for different purposes: search and authoritative booking validation. Changes to shared code or incompatible changes to HTTP or event contracts may require updating both services. The services also depend on shared infrastructure such as RabbitMQ and the gateway.

## 4. Performance

We tested the app with Locust at 10 to 2,000 users. We say it can handle a load if 95% of requests take under 500 ms and fewer than 1% fail. The charts, full analysis and limitations are in [the notebook](../performance/report.ipynb).

| | 10 users | 100 users | 2,000 users |
|---|---:|---:|---:|
| Requests per second | 5 | 48 | 936 |
| 95% of requests faster than | 12 ms | 19 ms | 140 ms |
| Slowest `apartments` request | 11 ms | 27 ms | 317 ms |
| Slowest `bookings` request | 15 ms | 31 ms | 541 ms |
| Failed requests | 0% | 0% | 0.09% |

- **Capacity:** the app handled at least 2,000 users. Throughput was still rising, so we did not reach its limit.
- **Slowest service:** `bookings` slows down the most. It also accounts for 49% of the service time at 2,000 users.
- **Where the time goes:** the steps recorded by Jaeger take only about 1 ms each on average, so most of the delay is probably requests waiting before a service picks them up.

Locust and the app ran on the same computer, so the results apply to that setup only. They were measured before the gateway fix in this checkpoint, which adds only one small check per request.

To repeat the test: `sh performance/run.sh`

## 5. Suggested improvements

- **Performance:** let each service handle more requests at once and repeat the load test. Add tracing to NGINX to make waiting time visible.
- **Observability:** add metrics and alerts for failed requests, worker health, outbox backlog and event delivery delays. Persist Jaeger traces if longer-term analysis is needed.
- **Resilience:** indicate when availability search may be outdated during a messaging outage. Extend the automated outage checks in CI to RabbitMQ, including a measurement of how long replicas take to catch up.
- **Modularity:** introduce explicit event schema versions and contract tests so that the two services can evolve independently. Maintain backwards compatibility when changing shared interfaces.

## 6. Conclusion

The experiments show that the system can trace operations across both microservices, preserve core functionality during controlled failures and recover replicated data after communication is restored. The independent Bookings deployment also shows that the Apartments service can remain available while another service is redeployed. The main trade-off is that asynchronous replication can temporarily produce outdated search results. The improvements above would make this behaviour easier to monitor and manage as the application grows. The load test shows that the app handles at least 2,000 users on our test computer, with bookings slowing down first.
