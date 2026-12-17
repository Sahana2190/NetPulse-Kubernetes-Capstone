# NetPulse Documentation

NetPulse is a Cisco-focused network monitoring platform for learning and lab use. It includes a React dashboard, FastAPI REST API, PostgreSQL database, SNMPv3 edge poller, Docker Compose deployment, and Kubernetes manifests.

## Contents

- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Local setup](#local-setup)
- [Docker Compose](#docker-compose)
- [Kubernetes with Minikube](#kubernetes-with-minikube)
- [Prometheus and Grafana Observability](observability.md)
- [API reference](#api-reference)
- [SNMPv3 configuration](#snmpv3-configuration)
- [Operations](#operations)
- [Testing](#testing)
- [Security](#security)
- [Troubleshooting](#troubleshooting)

## Architecture

```mermaid
flowchart LR
    Browser[Operator browser] --> Frontend[React and Nginx]
    Frontend -->|/api requests| API[FastAPI backend]
    Poller[Python SNMPv3 poller] -->|Device inventory| API
    Poller -->|Metrics and status| API
    API -->|SQL| Postgres[(PostgreSQL)]
    Poller -->|SNMPv3 authPriv| Devices[Cisco network devices]

    Compose[Docker Compose] -.-> Frontend
    Compose -.-> API
    Compose -.-> Poller
    Compose -.-> Postgres

    Kubernetes[Minikube or Kubernetes] -.-> Frontend
    Kubernetes -.-> API
    Kubernetes -.-> Poller
    Kubernetes -.-> Postgres
```

### Components

| Component | Purpose | Default port |
| --- | --- | --- |
| React frontend | Device inventory and metric dashboard | 8080 in Compose, 30080 in Kubernetes |
| Nginx | Static file server and `/api` reverse proxy | 80 |
| FastAPI | REST API, database operations, health checks | 8000 |
| Poller | SNMPv3 collection worker | None |
| PostgreSQL | Devices and metric persistence | 5432 |

## Prerequisites

For local Docker Compose:

- Docker Engine with Compose v2
- Git
- A Linux, macOS, or Windows lab environment

For Kubernetes:

- Docker
- `kubectl`
- Minikube
- 2 CPUs and at least 4 GB memory available to Minikube

## Local setup

```bash
git clone https://github.com/Sahana2190/NetPulse-Kubernetes-Capstone.git
cd NetPulse-Kubernetes-Capstone
cp .env.example .env
```

Edit `.env` before starting the stack. At minimum, set a unique `POSTGRES_PASSWORD`. Do not commit `.env`.

```bash
docker compose up --build
```

Open:

- Dashboard: http://localhost:8080
- API documentation: http://localhost:8000/docs
- Health: http://localhost:8000/health

Stop the stack:

```bash
docker compose down
```

Remove the PostgreSQL volume only when local data should be deleted:

```bash
docker compose down -v
```

## Docker Compose

The Compose services are named `netpulse-postgres`, `netpulse-backend`, `netpulse-poller`, and `netpulse-frontend`.

### Compose environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `POSTGRES_DB` | `netpulse` | Database name |
| `POSTGRES_USER` | `netpulse` | Database user |
| `POSTGRES_PASSWORD` | Required | Database password |
| `BACKEND_PORT` | `8000` | Host port for the backend |
| `FRONTEND_PORT` | `8080` | Host port for the dashboard |
| `POLL_INTERVAL` | `30` | Polling interval in seconds |
| `SNMP_TIMEOUT_SECONDS` | `3` | SNMP response timeout |
| `SNMP_RETRIES` | `1` | SNMP retry count |
| `SNMP_AUTH_PROTOCOL` | `sha` | Authentication protocol |
| `SNMP_PRIV_PROTOCOL` | `aes` | Privacy protocol |
| `SNMP_USERNAME` | Empty | SNMPv3 user |
| `SNMP_AUTH_KEY` | Empty | Authentication key |
| `SNMP_PRIV_KEY` | Empty | Privacy key |

### Compose commands

```bash
docker compose config
docker compose build
docker compose up -d
docker compose ps
docker compose logs -f netpulse-backend netpulse-poller
docker compose down
```

## Kubernetes with Minikube

Build and load the lab images:

```bash
docker build -t netpulse-backend:v1 ./backend
docker build -t netpulse-frontend:v1 ./frontend
docker build -t netpulse-poller:v1 ./poller

minikube start --driver=docker --cpus=2 --memory=4096
minikube image load netpulse-backend:v1
minikube image load netpulse-frontend:v1
minikube image load netpulse-poller:v1
```

Replace placeholders in `k8s/01-config-secret.yaml` or create a real Secret before applying manifests:

```bash
kubectl -n netpulse create secret generic netpulse-secret \
  --from-literal=POSTGRES_DB=netpulse \
  --from-literal=POSTGRES_USER=netpulse_admin \
  --from-literal=POSTGRES_PASSWORD='use-a-real-password' \
  --from-literal=DATABASE_URL='postgresql+psycopg://netpulse_admin:use-a-real-password@netpulse-postgres:5432/netpulse' \
  --from-literal=SNMP_USERNAME='' \
  --from-literal=SNMP_AUTH_KEY='' \
  --from-literal=SNMP_PRIV_KEY=''
```

Apply resources:

```bash
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-config-secret.yaml
kubectl apply -f k8s/02-postgres.yaml
kubectl apply -f k8s/03-backend.yaml
kubectl apply -f k8s/04-frontend.yaml
kubectl apply -f k8s/05-poller.yaml
kubectl get pods -n netpulse -w
kubectl get all,pvc -n netpulse
minikube service netpulse-frontend -n netpulse
```

Apply the monitoring resources `k8s/06-servicemonitor.yaml` and `k8s/07-alert-rules.yaml` only after installing the Prometheus Operator CRDs. See the [Prometheus and Grafana Observability guide](observability.md) for the full setup.

The frontend is exposed as NodePort `30080`.

### Kubernetes resources

- `00-namespace.yaml`: `netpulse` namespace
- `01-config-secret.yaml`: ConfigMap and placeholder Secret
- `02-postgres.yaml`: PostgreSQL persistent storage, deployment, and service
- `03-backend.yaml`: two backend replicas, health probes, and service
- `04-frontend.yaml`: two frontend replicas and NodePort service
- `05-poller.yaml`: single poller deployment
- `06-servicemonitor.yaml`: Prometheus scrape configuration for the backend
- `07-alert-rules.yaml`: backend availability and 5xx rate alerts

## API reference

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Backend and PostgreSQL health |
| `GET` | `/api/health` | Compatible API health route |
| `GET` | `/api/devices` | List devices |
| `POST` | `/api/devices` | Register a device |
| `DELETE` | `/api/devices/{id}` | Delete a device and metrics |
| `POST` | `/api/devices/{id}/status` | Update online or offline status |
| `GET` | `/api/metrics?device_id={id}&limit=100` | List recent metrics |
| `POST` | `/api/devices/{id}/metrics` | Record a metric |
| `GET` | `/api/summary` | Device and metric totals |

Example device registration:

```bash
curl -X POST http://localhost:8000/api/devices \
  -H 'Content-Type: application/json' \
  -d '{"name":"core-switch-01","host":"192.0.2.10","site":"HQ","vendor":"Cisco","snmp_port":161}'
```

## SNMPv3 configuration

Use only devices you are authorized to monitor.

Configure each Cisco device for SNMPv3 authPriv with credentials matching:

- `SNMP_USERNAME`
- `SNMP_AUTH_KEY`
- `SNMP_PRIV_KEY`
- `SNMP_AUTH_PROTOCOL`, default `sha`
- `SNMP_PRIV_PROTOCOL`, default `aes`

The poller currently retrieves:

- `system_uptime`
- `interface_count`
- Per-interface input octet counters
- Per-interface output octet counters

## Operations

### Docker operations

```bash
docker compose ps
docker compose logs -f netpulse-backend
docker compose logs -f netpulse-poller
docker compose restart netpulse-poller
```

### Kubernetes operations

```bash
kubectl get pods -n netpulse
kubectl get deployments -n netpulse
kubectl logs -n netpulse deploy/netpulse-backend --tail=50
kubectl logs -n netpulse deploy/netpulse-poller --tail=50
kubectl scale deployment/netpulse-backend -n netpulse --replicas=4
kubectl delete pod -n netpulse <backend-pod-name>
```

A deleted backend Pod should be recreated automatically by its ReplicaSet.

### Rolling update

```bash
docker build -t netpulse-backend:v2 ./backend
minikube image load netpulse-backend:v2
kubectl set image deployment/netpulse-backend backend=netpulse-backend:v2 -n netpulse
kubectl rollout status deployment/netpulse-backend -n netpulse
```

Rollback:

```bash
kubectl rollout undo deployment/netpulse-backend -n netpulse
```

## Testing

Backend:

```bash
cd backend
python -m pip install -r requirements-dev.txt
pytest
```

Poller:

```bash
cd poller
python -m pip install -r requirements-dev.txt
pytest
```

Frontend:

```bash
cd frontend
npm install
npm run build
```

Compose:

```bash
POSTGRES_PASSWORD=local-validation-only docker compose config --quiet
```

## Security

- Never commit `.env`, database passwords, SNMP keys, API tokens, or private keys.
- The Kubernetes Secret in source control must contain placeholders only.
- Bind local Compose ports to loopback interfaces.
- Restrict SNMPv3 network access to the poller.
- Use least-privilege database credentials.
- Add application authentication and TLS before production deployment.
- Consider NetworkPolicies, resource limits, database backups, and log retention.

## Troubleshooting

### Port already allocated

A host port may be occupied. Override it:

```bash
BACKEND_PORT=8001 FRONTEND_PORT=8081 docker compose up --build
```

### PostgreSQL password authentication failure

For an existing Docker volume, the stored database password may differ from the current environment. Use a fresh lab volume:

```bash
docker compose down -v
docker compose up --build
```

### Frontend API calls fail with 502

- Confirm `netpulse-backend` is healthy.
- Confirm Nginx proxies to `http://netpulse-backend:8000/api/`.
- Inspect backend and frontend logs.

### Kubernetes `ImagePullBackOff`

Load local images into Minikube:

```bash
minikube image load netpulse-backend:v1
minikube image load netpulse-frontend:v1
minikube image load netpulse-poller:v1
```

### Kubernetes `CrashLoopBackOff`

```bash
kubectl logs -n netpulse <pod-name>
kubectl describe pod -n netpulse <pod-name>
```

Check PostgreSQL readiness and `DATABASE_URL` secret values before investigating application code.

### Cleanup

```bash
kubectl delete namespace netpulse
minikube stop
```
