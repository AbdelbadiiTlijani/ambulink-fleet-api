# AmbuLink Fleet API: deployment plan

PDF version: [DEPLOYMENT_PLAN.pdf](DEPLOYMENT_PLAN.pdf)

Goal: 500+ ambulances sending one GPS position every 5 seconds, about 100 requests/s, with 99.5 % monthly availability. Numbers are targets or estimates to confirm in staging. The only measured figures come from the local k6 runs in the [README](../README.md#measured-results-20-dec-2026).

```mermaid
flowchart LR
    amb["Ambulances<br/>GPS every 5 s"] --> lb["Load balancer<br/>TLS"] --> api["API pods<br/>3 to 12"] --> pgb["PgBouncer"] --> db[("PostgreSQL<br/>primary + standby")]
    prom["Prometheus"] -.-> api
    prom --> graf["Grafana"]
    db --> bk["Backups<br/>second region"]
```

## Environments

Local runs on Docker Compose (this repository). Staging is a small Kubernetes cluster with test data, deployed and load tested with k6 on every merge. Production runs on managed Kubernetes across 3 zones and is deployed after a manual approval. The same image goes from staging to production, only the configuration changes.

## Infrastructure

Terraform creates the network, the cluster, the database and DNS, with one folder per environment and a remote state with locking. I chose managed Kubernetes (EKS, GKE or AKS) because a small team should not run its own control plane. A cloud load balancer terminates TLS and sends traffic to the ingress, then to the API pods. The API keeps no state, so any pod can answer any request. PostgreSQL is a managed service with a standby in another zone and automatic failover.

## Scaling

Start with 3 API pods, one per zone. This is an estimate to check in staging: on my laptop one pod with 1 vCPU handled 100 requests/s at about 40 % CPU and reached its limit between 100 and 150 requests/s. The autoscaler adds pods above 65 % CPU, up to 12. PgBouncer keeps the number of database connections low. Redis, WebSockets or a message queue come later, only if measurements show the need.

## Monitoring

Prometheus collects request rate, errors and latency, Grafana displays them and Alertmanager calls the on duty engineer. The objective is 99.5 % of requests without a server error over 30 days, and location updates under 300 ms at p95. Alerts fire when the error budget burns too fast, when p95 stays above 300 ms for 10 minutes or when the API is down for 1 minute. The 99.5 % must be proven with these measurements over time, the design alone does not guarantee it.

## Backups

Daily encrypted backups and continuous WAL archiving, copied to a second region. Retention is 7 days of point in time recovery, 4 weekly and 12 monthly backups. A restore is tested every month in staging. Targets: RPO 5 minutes, RTO about 2 minutes for a zone failure and 1 hour for a full restore. Rollback means redeploying the previous image, so database migrations stay backward compatible.

## Security

TLS on every connection. Secrets live in the cloud secret manager, never in Git. Access follows least privilege, network policies let only the API reach the database, containers run as non root and images are scanned in CI. Each ambulance must authenticate before going live.

## Costs

Start small with 3 nodes and let autoscaling follow traffic. Staging uses cheaper spot nodes and is stopped at night. Reserved pricing only after a few months of real usage.
