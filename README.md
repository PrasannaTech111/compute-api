# Compute API

A small REST API for managing simulated virtual compute instances — a scaled-down
version of what a cloud "Compute" team builds (think Linode/EC2-style instance
lifecycle management): create, list, inspect, update, and delete instances, backed
by a relational database.

## Why this project

Built to practice the exact shape of problem a cloud platform/compute team solves
day to day: REST APIs over a resource with real state transitions, input
validation, a relational data model, and a containerized, CI-tested deployment.

## Stack

- **FastAPI** — REST framework
- **SQLAlchemy** (ORM) + **Postgres** in Docker / **SQLite** for local/dev runs
- **Pydantic** — request/response validation
- **API-key authentication** — all `/instances` endpoints require an `X-API-Key` header
- **Rate limiting (Token Bucket algorithm)** — per-client request limiting on `/instances` and `/health`
- **Docker + docker-compose** — containerized app + database
- **GitHub Actions** — CI (tests + Docker build) on every push/PR
- **pytest** — test suite covering create/list/get/update/delete, validation errors, auth (missing/invalid key), and rate limiting

## API

| Method | Endpoint              | Description                        |
|--------|-----------------------|------------------------------------|
| GET    | `/health`              | Health check                       |
| POST   | `/instances`           | Create an instance                 |
| GET    | `/instances`           | List all (non-deleted) instances   |
| GET    | `/instances/{id}`      | Get a single instance              |
| PATCH  | `/instances/{id}`      | Update label/status                |
| DELETE | `/instances/{id}`      | Soft-delete an instance             |

Instances move through: `provisioning -> running -> stopped -> deleted`.

## Schema

![instances table schema](docs/schema.png)

## Dashboard

A small dashboard is served at `/` (same origin as the API, no separate server
needed) — stat cards (total/running/provisioning instances, regions in use) and
an instances table with create/delete actions. Open it in the browser, paste in
your API key under "X-API-Key" at the top, and it talks to the API directly.

## Authentication

Every `/instances` endpoint requires an `X-API-Key` header. `/health` is public
(so load balancers/orchestrators can probe it without credentials).

The expected key comes from the `API_KEY` environment variable. For local runs
without setting it, a dev-only default (`dev-only-insecure-key`) is used —
**never rely on that default outside local development.**

## Rate limiting

Every request to `/instances*` and `/health` is checked against a **Token
Bucket** rate limiter (one bucket per client, keyed by API key, falling back
to IP address). Each client gets a burst capacity of `RATE_LIMIT_CAPACITY`
requests (default 20), refilling continuously at `RATE_LIMIT_REFILL_PER_SEC`
requests/second (default 5). Requests beyond that get a `429 Too Many
Requests` response with a `Retry-After` header.

Token Bucket was chosen over a simple fixed-window counter because it has no
"reset edge" a client can exploit to burst 2x the limit right at a window
boundary — it smooths bursts while still enforcing a true sustained-rate cap.
See `app/rate_limiter.py` for the implementation and `tests/test_rate_limiter.py`
for the tests (including a live HTTP-level test confirming real `429`s).

Tune it per environment with env vars:
```bash
export RATE_LIMIT_CAPACITY=50
export RATE_LIMIT_REFILL_PER_SEC=10
```

## Running locally (SQLite, no Docker needed)

```bash
pip install -r requirements.txt
export API_KEY=some-local-dev-key   # optional; a dev default is used if unset
uvicorn app.main:app --reload
```

Then open:
- `http://localhost:8000/` for the dashboard
- `http://localhost:8000/docs` for interactive API docs (Swagger UI) — click
  "Authorize" and enter your API key to try protected endpoints directly from
  the browser.

## Running with Docker + Postgres

```bash
docker compose up --build
```

## Running tests

```bash
pytest -v
```

## Example usage

```bash
curl -X POST http://localhost:8000/instances \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-only-insecure-key" \
  -d '{"label": "web-1", "region": "ap-south-1", "plan": "nanode-1gb"}'

curl http://localhost:8000/instances -H "X-API-Key: dev-only-insecure-key"
```

## Possible next steps

- Pagination + filtering on `GET /instances`
- Background job queue for "real" provisioning delay instead of instant completion
- Per-endpoint rate limits (stricter on `POST /instances` than on reads)
