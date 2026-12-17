# NetPulse Kubernetes Capstone

NetPulse is a Cisco-focused network monitoring starter platform with a FastAPI service, React dashboard, PostgreSQL storage, and a separate SNMPv3 poller. It is designed to run locally with Docker Compose and can be deployed to Kubernetes.

## Features

- Register and remove monitored devices through the API or dashboard.
- Poll SNMPv3 system uptime and interface octet counters using authentication and privacy.
- Store timestamped measurements in PostgreSQL and view recent readings in the dashboard.
- Run API, poller, frontend, and database as separate containers.
- Deploy the same services with Kubernetes manifests.

For detailed setup, API, operations, security, and troubleshooting guidance, see [NetPulse Documentation](docs/README.md).

## System Flowchart

```mermaid
flowchart LR
    User[Operator] -->|Register devices / view metrics| UI[React Dashboard]
    UI -->|HTTP API requests| Nginx[Nginx Reverse Proxy]

    subgraph Docker[Docker Compose or Kubernetes Runtime]
        Nginx -->|/api| Backend[FastAPI Backend]
        Poller[SNMPv3 Edge Poller] -->|GET devices| Backend
        Poller -->|POST metrics and status| Backend
        Backend -->|Read and write data| DB[(PostgreSQL)]
        Poller -->|SNMPv3 authPriv| Cisco[Cisco Devices]
    end

    subgraph Deploy[Deployment Options]
        Compose[Docker Compose] --> Docker
        K8s[Minikube / Kubernetes] --> Docker
        Secret[ConfigMap and Kubernetes Secret] -.->|Environment settings| Backend
        Secret -.->|Database and SNMPv3 credentials| Poller
        Secret -.->|Database credentials| DB
    end
```

## Run locally

1. Copy `.env.example` to `.env`, set `POSTGRES_PASSWORD`, and use `FRONTEND_PORT=8080` unless that port is occupied.
2. Start the stack with `docker compose up --build`.
3. Open the dashboard at <http://localhost:8080> and the API docs at <http://localhost:8000/docs>.
4. Health checks are available at `/health` and `/api/health`.
4. Add an authorized device using its reachable address, SNMP port, and site. Configure matching SNMPv3 credentials in `.env`, then restart the poller.

The poller uses `SNMP_USERNAME`, `SNMP_AUTH_KEY`, and `SNMP_PRIV_KEY` and defaults to SHA authentication with AES privacy. Devices must be configured for SNMPv3 authPriv with matching credentials and permitted poller access. Only monitor systems you are authorized to administer.

## API

- `GET /api/health`: service and database readiness.
- `GET /api/devices`: list monitored devices.
- `POST /api/devices`: register a device (`name`, `host`, optional `site`, `snmp_port`).
- `DELETE /api/devices/{device_id}`: remove a device and its measurements.
- `GET /api/metrics?device_id={id}&limit=100`: recent metric samples.

## Tests and development

Backend tests run with `cd backend && python -m pip install -r requirements-dev.txt && pytest`. Poller tests run with `cd poller && python -m pip install -r requirements-dev.txt && pytest`. Frontend production assets can be checked with `cd frontend && npm install && npm run build`.

The API defaults to a local SQLite database for development and tests. Docker Compose and Kubernetes configure PostgreSQL. Before exposing this stack beyond a trusted development network, add authentication and authorization, TLS, managed secrets, network policies, resource limits, and database backup/retention policies.

## Kubernetes

Build and load the lab images before deploying:

```bash
docker build -t netpulse-backend:v1 ./backend
docker build -t netpulse-frontend:v1 ./frontend
docker build -t netpulse-poller:v1 ./poller

minikube start --driver=docker --cpus=2 --memory=4096
minikube image load netpulse-backend:v1
minikube image load netpulse-frontend:v1
minikube image load netpulse-poller:v1

kubectl apply -f k8s/
minikube service netpulse-frontend -n netpulse
```

Create or replace `netpulse-secret` with real database and SNMPv3 credentials before deployment; do not commit real values. The checked-in Secret manifest contains placeholders only.

## License

MIT. See [LICENSE](LICENSE).
