# AmbuLink Fleet API — cloud-native starter for 500+ ambulances

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

Technical test for the AmbuLink PFE subject **ING-06 "Cloud-native platform ready for 500+ ambulances"**.

> **Test instructions:** write a Docker Compose file for a simple API and a database, with a one-page deployment plan (environments, scaling, monitoring, backups).

| Deliverable | Where |
|---|---|
| Docker Compose file: API + PostgreSQL (required) | [`compose.yaml`](compose.yaml), [`Dockerfile`](Dockerfile), [`app/`](app) |
| One-page deployment plan (required) | [`docs/DEPLOYMENT_PLAN.md`](docs/DEPLOYMENT_PLAN.md) · [PDF](docs/DEPLOYMENT_PLAN.pdf) |
| Bonus: monitoring | Prometheus + Grafana, `--profile monitoring` ([`monitoring/`](monitoring)) |
| Bonus: load test | k6, 500 simulated ambulances, `--profile loadtest` ([`loadtest/`](loadtest)) |
| Bonus: CI | GitHub Actions: ruff, pytest, image build, compose smoke test ([`ci.yml`](.github/workflows/ci.yml)) |

All data is **fictional** (identifiers like `AMB-0001`, random coordinates). There is no personal or medical data.

## Results at a glance

| | Target (k6 threshold) | Measured locally, final nominal run | |
|---|---|---|---|
| Load | 500 ambulances × 1 update / 5 s ≈ 100 req/s | 29,999 updates in the 5 min steady phase (≈ 100 req/s) | ✅ |
| p95 latency of location updates | < 300 ms | **38.8 ms** (p99 205.9 ms) | ✅ |
| HTTP error rate | < 1 % | **0.00 %** (39,768 requests) | ✅ |
| Limit of one API replica (1 vCPU) | — (stress test) | saturates between **~100 and ~150 req/s** (two runs), CPU-bound, DB at ~35 % CPU | info |

Measured on one laptop with k6 on the same Docker host: an **order of magnitude**, not production capacity. Targets for production (99.5 % availability, Kubernetes sizing) are **estimates to validate in staging**. Details, all six runs and Grafana screenshots: [Load test](#load-test-k6).

## Architecture (local)

```mermaid
flowchart LR
    subgraph host["Developer machine (Docker Compose)"]
        direction LR
        subgraph edge["network: edge (published on 127.0.0.1 only)"]
            api["api<br/>FastAPI + Uvicorn<br/>non-root · read-only FS<br/>:8000"]
            prom["prometheus<br/>:9090<br/>(profile monitoring)"]
            graf["grafana<br/>:3000<br/>(profile monitoring)"]
        end
        subgraph backend["network: backend (internal, no internet)"]
            db[("db<br/>PostgreSQL 16<br/>volume pgdata<br/>no published port")]
            k6["k6<br/>500 ambulances<br/>(profile loadtest)"]
        end
    end
    client["curl / Swagger UI"] -->|HTTP :8000| api
    api -->|"SQL (pool 10+10)"| db
    prom -->|"scrape /metrics 15 s"| api
    graf -->|PromQL| prom
    k6 -->|"PATCH /location every 5 s"| api
```

The API container is attached to both networks; PostgreSQL lives only on the internal `backend` network and has no published port. Startup order follows health checks: `db` (`pg_isready`), then `api` (`/health/ready`), then Prometheus and k6.

The production target (Kubernetes, managed PostgreSQL HA, Terraform, SLOs, backups) is described in the [deployment plan](docs/DEPLOYMENT_PLAN.md).

## Tech choices

| Choice | Why | Alternative considered |
|---|---|---|
| **FastAPI** (Python 3.12) | Pydantic validation and OpenAPI/Swagger for free, small code base; measured ~100 req/s at ~40 % of one vCPU | Spring Boot: heavier for a 3–4 h test |
| **PostgreSQL 16** | ACID, check constraints, mature managed offers (RDS, Cloud SQL) with HA and PITR, PostGIS / TimescaleDB later | MongoDB: weaker fit for relational fleet data |
| **SQLAlchemy 2 + psycopg 3**, sync | Simple and well known; FastAPI runs sync endpoints in a thread pool; a bounded connection pool protects the DB | async stack: more complexity for no measured gain at this load |
| **One Uvicorn process per container** | Kubernetes scales replicas; one process keeps memory predictable and Prometheus metrics simple | Gunicorn with N workers: needs Prometheus multiprocess mode |
| **prometheus-client**, hand-written middleware | 4 metrics (RED + saturation) with route templates as labels, no extra framework | instrumentator libraries: more magic to explain |
| **k6** | Scriptable in JS, thresholds in code, official Docker image, named in the subject | Locust, JMeter |

## Quick start

Requirements: Docker with Compose v2 (tested with Docker 28.3 / Compose 2.38 on Docker Desktop for Windows).

```bash
cp .env.example .env              # then change the passwords
docker compose up --build -d      # api + db
docker compose ps                 # both services should be "healthy"
```

- Swagger UI: <http://localhost:8000/docs> · ReDoc: <http://localhost:8000/redoc>
- Metrics: <http://localhost:8000/metrics>

Optional profiles:

```bash
docker compose --profile monitoring up -d        # Prometheus :9090, Grafana :3000 (admin / GRAFANA_ADMIN_PASSWORD)
docker compose --profile loadtest run --rm k6    # 500 ambulances, ~9 min
docker compose --profile test run --rm --build tests   # pytest against a throwaway DB
docker compose down          # stop (keeps data)
docker compose down -v       # stop and delete volumes
```

The Grafana dashboard **AmbuLink Fleet API** and the datasource are provisioned automatically. Alerts can be seen at <http://localhost:9090/alerts>.

> **Windows:** Hyper-V sometimes reserves port 3000 ("access forbidden" on bind). Set `GRAFANA_PORT=3300` (or any free port) in `.env`.

## API

| Method | Path | Purpose | Codes |
|---|---|---|---|
| `POST` | `/ambulances` | Register a fictional ambulance (`id` = `AMB-` + 4–6 digits) | 201, 409 duplicate, 422 |
| `GET` | `/ambulances?status=&limit=&offset=` | List with filter and pagination (`limit` ≤ 500) | 200, 422 |
| `GET` | `/ambulances/{id}` | Get one ambulance | 200, 404, 422 |
| `PATCH` | `/ambulances/{id}/location` | Update GPS position (`latitude` −90..90, `longitude` −180..180) and optionally `status` | 200, 404, 422 |
| `GET` | `/health/live` | Liveness: process is up (does **not** check the DB) | 200 |
| `GET` | `/health/ready` | Readiness: runs `SELECT 1` on PostgreSQL | 200, 503 |
| `GET` | `/metrics` | Prometheus metrics | 200 |

Statuses: `available`, `en_route`, `on_site`, `out_of_service`. Unknown fields are rejected (`extra="forbid"`), and the database repeats the checks with `CHECK` constraints. If PostgreSQL goes down, the API answers `503 Database unavailable` rather than a stack trace.

### curl examples

```bash
curl -X POST localhost:8000/ambulances -H 'Content-Type: application/json' \
     -d '{"id": "AMB-0001"}'

curl -X PATCH localhost:8000/ambulances/AMB-0001/location -H 'Content-Type: application/json' \
     -d '{"latitude": 36.8065, "longitude": 10.1815, "status": "en_route"}'

curl localhost:8000/ambulances/AMB-0001
curl "localhost:8000/ambulances?status=en_route&limit=20"
curl -i localhost:8000/health/ready
```

Every response carries an `x-request-id` header (taken from the request or generated), and every request is logged as one JSON line:

```json
{"ts": "2026-12-20T20:00:04.537+00:00", "level": "INFO", "logger": "ambulink", "message": "http_request", "request_id": "6a33…", "method": "PATCH", "route": "/ambulances/{ambulance_id}/location", "path": "/ambulances/AMB-0001/location", "status": 200, "duration_ms": 8.3}
```

## Docker hardening

- Multi-stage `Dockerfile` (`builder` → `test` → `runtime`), pinned base image `python:3.12.8-slim-bookworm`, pinned dependencies, `.dockerignore`.
- Runs as **non-root** user `app` (uid 10001), `read_only` root filesystem, `cap_drop: ALL`, `no-new-privileges`.
- CPU and memory limits on `api` and `db`; `restart: unless-stopped`.
- Secrets come from `.env` (git-ignored). Compose **refuses to start** if a password is missing (`${VAR:?}`), so there is no silent default password.
- Published ports are bound to `127.0.0.1` only.

### Local vs production

| | This repo (local) | Production |
|---|---|---|
| Orchestration | Docker Compose, one host | Managed Kubernetes, 3 zones, HPA, PDB |
| Database | One container + named volume | Managed PostgreSQL HA, PITR backups, encryption at rest |
| Secrets | `.env` file | Secret Manager + External Secrets, rotation |
| TLS | none (localhost) | TLS at the load balancer and to the DB |
| Schema | `create_all` at startup | Versioned Alembic migrations run as a pre-deploy job |
| Scaling | 1 API container | 3–12 replicas + PgBouncer (initial estimate, to validate in staging) |
| Monitoring | Prometheus + Grafana, alerts visible in UI | + Alertmanager routing to on-call, Loki, long retention |
| Auth | none (test scope) | OAuth2 / mTLS per ambulance device |

## Tests

```bash
docker compose --profile test run --rm --build tests                              # pytest
docker compose --profile test run --rm tests sh -c "ruff check . && ruff format --check ."
```

24 tests cover registration, duplicates, validation errors, 404s, location update persistence, filters and pagination, liveness vs readiness (with a simulated DB outage), bounded metric labels and request-id propagation. They run against a real PostgreSQL (in-memory `tmpfs`), not SQLite, so they also exercise the `UPDATE … RETURNING` query and the `CHECK` constraints.

## Load test (k6)

**Hypothesis:** 500 ambulances, each sending one position every **5 s** (±10 % jitter, request time included) → expected **100 req/s** steady. One k6 virtual user = one ambulance, so the traffic shape is realistic: concurrent, steady, not a burst loop.

**Profile:** fleet registered in `setup()` (idempotent), ramp 100 → 300 → 500 ambulances (1 min each), **5 min steady at 500**, 30 s ramp-down.

**Thresholds (pass/fail targets, not results):**

| Metric | Target |
|---|---|
| p95 latency of location updates (steady phase) | < 300 ms (p99 < 1 s) |
| HTTP error rate | < 1 % |
| Throughput (steady phase) | ≥ 90 % of the theoretical count (500 / 5 s × 300 s = 30,000 → ≥ 27,000 updates) |

Override with `K6_AMBULANCES`, `K6_INTERVAL_S`, `K6_STEADY` (e.g. `K6_INTERVAL_S=1 K6_STEADY=2m` for a 500 req/s stress test).

### Measured results (20 Dec 2026)

**Machine:** laptop, Intel Core i5-12450H (8 cores / 12 threads), 16 GB RAM, Windows 11, Docker Desktop 28.3 (WSL2, 12 vCPU / 7.6 GiB). Containers limited to **1 vCPU / 256 MiB (api)** and **1 vCPU / 512 MiB (db)**. k6 runs **on the same host**, so it competes for CPU. CPU was sampled with `docker stats` every 10 s.

| Run | Load | Steady-phase updates (target) | p95 / p99 (steady) | HTTP errors | API CPU (median / max) | Verdict |
|---|---|---|---|---|---|---|
| 1. Nominal, first try | 500 ambulances / 5 s | 30,007 (≥ 27,000) | **330.7 ms** / 595 ms | 0.22 % (88 *connection reset by peer*) | not sampled | ❌ p95 |
| 2. Nominal, keep-alive fix | 500 / 5 s | 29,995 | 42.5 ms / 192 ms | 1.25 % = exactly the 500 setup `409`s (bug in the test script) | 40 % / 99 % | ❌ test bug |
| **3. Nominal, final** | **500 / 5 s ≈ 100 req/s** | **29,999** | **38.8 ms / 205.9 ms** | **0.00 %** | **40 % / 74 %** | ✅ all thresholds |
| 4. Stress | 500 / 1 s (500 req/s asked) | 18,130 in 120 s ≈ **151 req/s** | 3.88 s / 4.32 s | 0.00 % | 98 % / 100 % (saturated) | ❌ expected: limit found |
| 5. Nominal, fresh clone (screenshot run, 3 min steady) | 500 / 5 s | 17,991 (≥ 16,200) | 32.0 ms / 183.8 ms | 0.00 % | not sampled | ✅ all thresholds |
| 6. Stress, fresh clone (screenshot run, 90 s steady) | 500 / 1 s | 8,773 in 90 s ≈ **97 req/s** | 6.64 s / 6.85 s | 0.00 % | not sampled | ❌ expected: limit found |

**What the runs taught:**

- **Run 1 → 2:** Uvicorn closes idle keep-alive connections after **5 s** by default, exactly the GPS period. Clients reused connections that the server was closing → resets, reconnections and tail latency. With `--timeout-keep-alive 75` (longer than client idle time and than the usual 60 s cloud load balancer idle timeout), resets dropped to **0** and p95 dropped from 330.7 ms to 42.5 ms.
- **Run 2 → 3:** `setup()` re-registers the fleet; the `409 Conflict` answers were counted as failures by k6. They are now declared as expected statuses. The API was not at fault.
- **Runs 4 and 6:** one replica limited to 1 vCPU **plateaus between ~100 and ~150 req/s**. The spread between the two runs is itself a result: on a shared laptop (k6, Chrome for the screenshot and Docker Desktop on the same CPU) saturation is not a stable number. The API is CPU-bound (~100 %), while PostgreSQL stays at ~35 % of its CPU. No request failed, but latency grew to seconds (queueing). The bottleneck is the Python process, not the database.
- **Runs 5 and 6** were run on a **fresh clone** of the repository (`git clone` → `cp .env.example .env` → `docker compose up --build -d`) while capturing the dashboards below.

#### Grafana during the load tests (real captures, fresh clone)

Nominal run 5 (500 ambulances, one update every 5 s): ramp-up then a flat ~100 req/s, p95 around 25–50 ms, no 5xx.

![Grafana dashboard during the nominal k6 run](docs/images/grafana-nominal-100rps.png)

Stress run 6 (500 ambulances, one update per second): throughput stuck around 100–150 req/s instead of 500, up to ~500 requests queued in flight, latency in seconds, still no 5xx. That is why the plan alerts on latency and not only on errors. The latency panel tops out at **5 s** because it is the highest histogram bucket; k6 measured the real p95 at 6.64 s.

![Grafana dashboard during the stress k6 run](docs/images/grafana-stress-500rps.png)

**Estimate for Kubernetes sizing (not a measurement, to validate in staging):** if one replica serves 100 req/s at ~40 % of a vCPU and saturates between ~100 and ~150 req/s, the assumed ×3 peak (300 req/s) needs at least 3 replicas of this size, and the HPA must add more before saturation. Hence the plan starts with **3 replicas** (one per zone) and an HPA at 65 % CPU; the maximum of 12 is a safety cap, not a forecast. These figures come from one laptop with k6 on the same host. Kubernetes nodes, the network path and a managed database will behave differently, so the staging k6 run is what sets the real requests, limits and HPA thresholds.

Reproduce: `docker compose --profile loadtest run --rm k6` (summary in `loadtest/results/summary.json`).

## Scaling to 500+ ambulances (and beyond)

1. **Measure first:** the k6 test above gives the CPU cost per req/s for one replica → sets Kubernetes requests/limits and HPA thresholds.
2. **Scale out the stateless API** (3 → 12 replicas behind a load balancer, initial estimate); scale the DB vertically and add **PgBouncer** so connections stay bounded.
3. **Only when measurements show the need:** WebSocket + Redis pub/sub for live dispatch maps, a queue with batched inserts for write bursts, TimescaleDB/partitioning for position history.

Details: [deployment plan](docs/DEPLOYMENT_PLAN.md).

## Limitations and next steps

- No authentication or rate limiting (out of scope; required before any real use).
- Only the last position is stored; there is no history table.
- `create_all` instead of Alembic migrations.
- Load test run on one laptop with API and k6 on the same Docker host: the results show the order of magnitude, not production capacity.
- No Alertmanager or log aggregation locally (Loki, OpenTelemetry traces are next).
- Terraform and Kubernetes manifests are described in the plan, not implemented (no paid cloud resources for a test).

## Repository layout

```
app/                FastAPI application (routes, models, schemas, logging, metrics)
tests/              pytest suite (runs in Docker against PostgreSQL)
monitoring/         Prometheus config + alert rules, Grafana provisioning + dashboard
loadtest/           k6 script (results/ is git-ignored)
docs/               one-page deployment plan (Markdown + PDF), Grafana screenshots in docs/images/
.github/workflows/  CI
```
