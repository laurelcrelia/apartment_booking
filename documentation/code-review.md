# Code review: service boundaries, communication, data and independence

Our evaluation of this project against questions 1, 2, 3 and 5 of the course's code review slides (checkpoint 6). It builds on [the Dimora team's review of our repository](apartment-booking-review.html), made at commit `042af12`; in exchange we wrote [a review of theirs](dimora-review.html). Each section says how the code answers the question now, what we changed because of the review, and what we left as it is.

| Requirement | Where |
|---|---|
| Separate microservices | `apartments_service/`, `bookings_service/`; neither imports the other |
| Separate Dockerfiles | `apartments_service/Dockerfile`, `bookings_service/Dockerfile` |
| Separate databases | `apartments.db` and `bookings.db`, each in its own Docker volume |
| RabbitMQ for frequent changes | every apartment and booking change, in both directions |
| Direct calls for rare cases | the check before deleting an apartment; looking up an apartment the booking service doesn't know yet |

## 1. Service boundaries

*What does each service do? Is any responsibility duplicated or split awkwardly?*

- The **apartments service** adds, edits and removes apartments, and searches which are free for a stay.
- The **booking service** creates, changes and cancels bookings, and rejects overlapping ones.

**Changed:** `/api/health` was answered by the booking service about itself only, so it said "ok" while apartments was down. It now answers `503` unless both services respond. Each service also has its own check, `/api/apartments/health` and `/api/bookings/health`, which Docker uses.

**Left as it is:**

- The overlap condition exists in both services. Search needs it on the apartments service's copy of the bookings, so that search works while the booking service is down. Only the booking service's check decides whether a booking is accepted. If the rule changes, both must change.
- The booking service serves the API specification for both services, because the API is documented as one.

## 2. Communication

*How do services communicate? What happens if a request times out or another service is unavailable?*

| Channel | Used for | Why |
|---|---|---|
| RabbitMQ events | every change to an apartment or a booking | Frequent. The sender doesn't wait, and each service keeps a copy of what it needs from the other |
| Direct HTTP | active bookings before an apartment is deleted | Rare, and needs the current answer, not a copy |
| Direct HTTP | an apartment that isn't in the booking service's copy yet | Rare: only just after it was added |

Each change and its event are saved in one transaction (outbox), so no event is lost while RabbitMQ is down. Consumers skip events they have already applied and ignore older versions.

| Situation | What happens |
|---|---|
| Apartments is down | Bookings work for known apartments; apartment requests answer `503` |
| Bookings is down | Apartments and search work; deleting an apartment answers `503` |
| RabbitMQ or a worker is down | Both APIs work; the copies catch up later |
| A service hangs | The other service gives up after 3 seconds, the gateway after 10; both answer `503` |

**Changed:**

- The pages needed both services and failed if either was down. Each page now shows its own service's data and says what is missing.
- The gateway waited up to 60 seconds for a service that hangs. It now waits 10, and CI tests this by pausing a container.
- An apartment event with a missing value made the bookings worker retry it forever, holding up later events. It is now logged and dropped.

**Left as it is:** a direct call is not retried; the caller gets a `503` and can try again.

## 3. Data ownership

*Which service owns each piece of data? Does one service access another service's database directly?*

| Data | Owner | Copy in the other service |
|---|---|---|
| Apartments | apartments service, `apartments.db` | `apartments_replica` in `bookings.db` |
| Bookings | booking service, `bookings.db` | `bookings_replica` in `apartments.db`, without guest names |

No service opens the other's database: each container mounts only its own service's volume. Events update the copies; the booking service also adds an apartment it had to look up.

**Changed:** the script that imports data from the old JSON version wrote into both databases. Each service now imports its own part.

**Left as it is:** the copies can lag a moment behind, so search may briefly show an apartment that was just booked. A double booking is still impossible, because the booking service checks its own table. A booking made between the delete check and the delete can end up pointing to a removed apartment; we accept this, as described in [gateway-plan.md](gateway-plan.md#consistency-trade-offs).

## 5. Independence

*Can a service be built, tested and deployed without changing the others? What dependencies make this difficult?*

**Changed:** all containers ran from one image holding both services. Each service now has its own Dockerfile and image without the other's code, which CI checks. One service can be rebuilt and redeployed alone:

```sh
docker compose up -d --build --no-deps bookings bookings-worker
```

**What still ties them together:**

- Both use the shared `common/` package and one `requirements.txt`, so a change there means rebuilding both.
- Events have no format version. Adding a field is safe; renaming or removing one means updating both services.
- Compose starts bookings after apartments, and each service needs the other's URL to start.
- One test suite and one CI pipeline cover both.

For a project of this size we prefer this to copying the shared code or splitting the pipeline.
