# AmbuLink Fleet API

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

My submission for the AmbuLink technical test, subject ING-06 (cloud-native platform for 500+ ambulances).

It contains a small FastAPI service that tracks a fleet of fictional ambulances, a PostgreSQL database, a Docker Compose setup to run both, and a one-page deployment plan for production. I also added monitoring with Prometheus and Grafana, a k6 load test that simulates 500 ambulances, and a GitHub Actions pipeline.

Deployment plan: [PDF](docs/DEPLOYMENT_PLAN.pdf) or [Markdown](docs/DEPLOYMENT_PLAN.md)

## Run it

You need Docker with Compose v2.

```bash
cp .env.example .env        # then set your own passwords
docker compose up --build -d
```

The API is on http://localhost:8000 and the Swagger docs are on http://localhost:8000/docs.

Optional parts:

```bash
docker compose --profile monitoring up -d              # Prometheus :9090, Grafana :3000
docker compose --profile loadtest run --rm k6          # 500 ambulances, about 9 minutes
docker compose --profile test run --rm --build tests   # automated tests
```

On Windows, if port 3000 is already reserved, set `GRAFANA_PORT=3300` in `.env`.

## API

| Method | Path | Description |
|---|---|---|
| POST | `/ambulances` | Register an ambulance, for example `{"id": "AMB-0001"}` |
| GET | `/ambulances` | List ambulances, with `status`, `limit` and `offset` filters |
| GET | `/ambulances/{id}` | Get one ambulance |
| PATCH | `/ambulances/{id}/location` | Update its GPS position and, optionally, its status |
| GET | `/health/live` | The process is running |
| GET | `/health/ready` | The database is reachable |
| GET | `/metrics` | Prometheus metrics |

```bash
curl -X PATCH localhost:8000/ambulances/AMB-0001/location \
     -H 'Content-Type: application/json' \
     -d '{"latitude": 36.8065, "longitude": 10.1815, "status": "en_route"}'
```

All data is fictional. There is no personal or medical data.

## Load test results

Hypothesis: 500 ambulances each send their position every 5 seconds, which gives about 100 requests per second.

I ran the test on my laptop, with the API limited to 1 vCPU and k6 on the same machine.

| | Target | Measured |
|---|---|---|
| Throughput | about 100 req/s | 100 req/s for 5 minutes |
| p95 latency | under 300 ms | 38.8 ms |
| Errors | under 1 % | 0 % |

A stress test showed that one API container reaches its limit between 100 and 150 req/s. The deployment plan therefore starts with 3 replicas. This is an estimate that needs to be validated in staging.

![Grafana during the load test](docs/images/grafana-nominal-100rps.png)

## Project structure

```
app/          FastAPI application
tests/        pytest tests, run against a real PostgreSQL
monitoring/   Prometheus configuration, alert rules and Grafana dashboard
loadtest/     k6 script
docs/         deployment plan and screenshots
```

## Limits

There is no authentication, only the last position of each ambulance is stored, and the Terraform and Kubernetes parts are described in the plan but not implemented.
