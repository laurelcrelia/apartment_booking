# Running with Docker: details

The [README](../README.md#quick-start) has the commands for everyday use. This page explains what runs, where the data lives, how the secrets work, and how to upgrade from older versions.

## Containers

`docker compose up -d --build --wait` starts seven containers and returns once all of them are healthy:

| Container | What it does |
|---|---|
| `nginx` | gateway: the only published port (`127.0.0.1:8000`); serves the frontend, routes `/api/apartments` to `apartments` and the rest of `/api` to `bookings` |
| `apartments` | apartments service (`/api/apartments`, including availability search) |
| `bookings` | booking service (`/api/bookings`) |
| `apartments-worker` | publishes the apartments service's events, and updates its bookings replica from booking events |
| `bookings-worker` | publishes the booking service's events, and updates its apartments replica from apartment events |
| `rabbitmq` | message broker; management UI on <http://localhost:15672> (user `booking`, password from `.env`) |
| `jaeger` | tracing; UI on <http://localhost:16686>. Keeps traces in memory only, so they are gone after a restart |

Only `nginx`, the RabbitMQ UI and the Jaeger UI are published, on `127.0.0.1`, so they can't be reached from other machines.

**Health checks.** `/api/health` answers for the whole app: `503` if either service is down. Docker checks each service by its own `/api/apartments/health` or `/api/bookings/health`, so an outage of one doesn't mark the other unhealthy. Each worker runs two tasks, an outbox relay and an event consumer, and counts as healthy only while both are connected to RabbitMQ and working: each task writes a heartbeat file, and the health check (`python -m common.health`) fails if either is older than 30 seconds. If a task stops for good, the worker exits and Docker restarts it.

**Tracing.** The services and workers send their spans to `jaeger` (OTLP over HTTP, port 4318 inside the Compose network). In the Jaeger UI, pick a service such as `bookings` and open a trace: creating a booking shows the `POST /api/bookings` request with each SQL statement it ran, the apartment lookup it made in `apartments` (if any), and later the `bookings-worker` publishing the event and the `apartments-worker` processing it. The event carries the request's trace context through the outbox and RabbitMQ to do that. SQL spans show the statement but not its parameters; statements outside a request or event, like the relay polling its outbox, are not recorded. Nothing waits for Jaeger: if it is down, spans are dropped and the app works as before.

**When a service is down,** `nginx` answers its part of the API with the usual JSON `503 service_unavailable`, and the other service keeps working:

- with `apartments` down, bookings (including creating them) still work;
- with `bookings` down, apartments and availability search still work, but deleting an apartment answers `503`, since it needs the booking service's check.

A service that hangs counts as down too: `nginx` waits at most 10 seconds for an answer, and the services wait 3 seconds for each other.

The pages do the same: each one shows its own service's data, with a notice about what is missing from the other.

## Images

Each service has its own Dockerfile and image, holding only its own code and the shared `common/` package, so one can be rebuilt and redeployed without the other, for example with `docker compose up -d --build --no-deps bookings bookings-worker`. A service's API and its worker run from the same image with different commands.

| Dockerfile | Image | Used by |
|---|---|---|
| `apartments_service/Dockerfile` | `apartment-booking-apartments` | `apartments`, `apartments-worker` |
| `bookings_service/Dockerfile` | `apartment-booking-bookings` | `bookings`, `bookings-worker` |
| `booking_cli/Dockerfile` | `apartment-booking-cli` | `cli` |
| `tests/Dockerfile` | `apartment-booking-tests` | `tests` |

They are all built from the repository root, because the services share `common/`. A change in `common/` means rebuilding both.

The CLI's image is built the first time you use it, and `docker compose up --build` doesn't update it. After pulling a new version, run `docker compose build cli`.

## Data

Each service has its own volume and SQLite database:

| Volume | Contents |
|---|---|
| `booking-data` | `/data/bookings.db` |
| `apartments-data` | `/data/apartments.db` |
| `rabbitmq-data` | RabbitMQ's queues |

They survive `docker compose down` and image rebuilds; only `docker compose down -v` deletes them.

## Secrets

The only secret is the RabbitMQ login. It is never stored in the repository: Compose reads it from a `.env` file next to `compose.yaml` (or from environment variables), and refuses to start if `RABBITMQ_PASSWORD` is missing. `.env` is git-ignored and excluded from the Docker build context, so it can't end up in a commit or an image. `.env.example` lists the settings:

| Variable | Default | Meaning |
|---|---|---|
| `RABBITMQ_PASSWORD` | (required) | RabbitMQ password; letters and digits only, since it goes into an `amqp://` URL |
| `RABBITMQ_USER` | `booking` | RabbitMQ user name |

The workers get the login as `RABBITMQ_URL`, which Compose builds from these. CI generates a new random password for every run, so the pipelines need no stored secret.

RabbitMQ only applies the login when its `rabbitmq-data` volume is first created. To change the password later, change it in RabbitMQ too, then restart the services that connect:

```sh
docker compose exec rabbitmq rabbitmqctl change_password booking 'NEW_PASSWORD'
# put NEW_PASSWORD into .env, then:
docker compose up -d
```

## Upgrading from older versions

Data is kept across upgrades. Apartments and bookings that existed before their events did are announced once automatically when their worker first starts, so the replicas learn about them. A few versions need a one-time step:

**From the version with the `web` container** (before the cleanup): the service is now called `bookings`. Remove the old container with `docker compose up -d --build --wait --remove-orphans`. The CLI is now `docker compose run --rm cli ...`.

**From a version with the built-in `booking`/`booking` RabbitMQ login:** either keep that password (`RABBITMQ_PASSWORD=booking` in `.env`) or change it as described under [Secrets](#secrets).

**From the JSON version** (everything in `/data/data.json`): start the new version once so both volumes exist, then let each service copy its own part in, keeping all IDs:

```sh
docker compose up -d --build --wait
docker compose run --rm --no-deps -v booking-data:/old:ro --entrypoint python apartments \
  -m apartments_service.migrate /old/data.json
docker compose run --rm --no-deps --entrypoint python bookings \
  -m bookings_service.migrate /data/data.json
```

**From the first SQLite version** (`apartments.db` still in `booking-data`): move it to the apartments service's volume:

```sh
docker compose up -d --build --wait
docker compose stop apartments
docker compose run --rm --no-deps -v booking-data:/old --entrypoint sh apartments \
  -c 'rm -f /data/apartments.db*; cp /old/apartments.db /data/'
docker compose start apartments
```

## Settings

The services are configured through environment variables; `compose.yaml` sets them for Docker.

| Variable | Used by | Default | Meaning |
|---|---|---|---|
| `APARTMENTS_DB` | apartments service and worker | `apartments.db` | apartments database |
| `BOOKINGS_DB` | booking service and worker | `bookings.db` | bookings database |
| `APARTMENTS_URL` | booking service | (required) | apartments service, to look up apartments its replica doesn't know yet |
| `BOOKINGS_URL` | apartments service | (required) | booking service, asked for active bookings before deleting an apartment |
| `RABBITMQ_URL` | workers | (required) | RabbitMQ to publish to and consume from, including the login |
| `TRUSTED_PROXIES` | both services | `0` | number of reverse proxies in front whose `X-Forwarded-*` headers to trust; Compose sets `1` for nginx. Leave it at `0` when a service is reachable directly |
| `API_URL` | CLI | `http://localhost:8000` | the app the CLI talks to |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | services and workers | (unset: no tracing) | where to send traces; Compose sets `http://jaeger:4318` |
| `APP_PORT` | Compose | `8000` | port the app is published on |
| `JAEGER_UI_PORT` | Compose | `16686` | port the Jaeger UI is published on |

## Building for a specific Python version

```sh
docker build -f bookings_service/Dockerfile --build-arg PYTHON_VERSION=3.9 -t apartment-booking-bookings:py3.9 .
```
