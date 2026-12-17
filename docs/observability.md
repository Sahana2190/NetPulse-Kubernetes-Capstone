# NetPulse Observability Lab

This guide adds Prometheus and Grafana monitoring to the existing NetPulse Kubernetes deployment. It uses the database-backed FastAPI API and the manifests in this repository; it does not replace the application deployment.

## What You Will Run

| Component | Purpose | Local address |
| --- | --- | --- |
| NetPulse API | HTTP request counters and latency histograms | `http://localhost:8000/metrics` |
| Prometheus | Scrape storage, queries, and alert evaluation | <http://localhost:9090> |
| Grafana | NetPulse observability dashboard | <http://localhost:3000> |

The API's `/metrics` endpoint is instrumented by `prometheus-fastapi-instrumentator`. The `/simulate-error` route is for a deliberate HTTP 500 drill. The optional poller does not currently expose its own metrics endpoint.

## Prerequisites

- Docker Engine
- `kubectl`
- Minikube with 2 CPUs and at least 4 GB of memory available
- Helm v3
- `curl`

Check the installed tools:

```bash
docker --version
kubectl version --client
minikube status
helm version
```

Start Minikube if it is stopped:

```bash
minikube start --driver=docker --cpus=2 --memory=4096
```

## Deploy NetPulse

Follow the [Kubernetes setup guide](README.md#kubernetes-with-minikube) to configure the application Secret and build the application images. This Minikube profile uses containerd: build with host Docker, then load the images with `minikube image load`.

Apply the application resources first. Do not apply the ServiceMonitor or PrometheusRule until the monitoring chart has installed their custom resource definitions:

```bash
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-config-secret.yaml
kubectl apply -f k8s/02-postgres.yaml
kubectl apply -f k8s/03-backend.yaml
kubectl apply -f k8s/04-frontend.yaml
kubectl apply -f k8s/05-poller.yaml
kubectl -n netpulse rollout status deployment/netpulse-backend
kubectl -n netpulse get pods,svc
```

If the backend is already deployed and you change its source, rebuild and reload the image, then restart the deployment so Kubernetes replaces pods using the existing tag:

```bash
docker build -t netpulse-backend:v1 ./backend
minikube image load netpulse-backend:v1
kubectl -n netpulse rollout restart deployment/netpulse-backend
kubectl -n netpulse rollout status deployment/netpulse-backend
```

## Install Prometheus and Grafana

The `monitoring-values.yaml` file configures three days of Prometheus retention, enables ServiceMonitor discovery across namespaces, and keeps Grafana on a cluster-internal service.

Choose a unique, lab-only Grafana password. Do not put it in a checked-in values file:

```bash
export GRAFANA_ADMIN_PASSWORD='replace-with-a-unique-lab-password'
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
helm upgrade --install netpulse-mon prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --values monitoring-values.yaml \
  --set-string grafana.adminPassword="$GRAFANA_ADMIN_PASSWORD"
kubectl -n monitoring get pods
```

Wait for the Operator CRDs before applying the custom monitoring resources:

```bash
kubectl wait --for=condition=Established --timeout=120s \
  crd/servicemonitors.monitoring.coreos.com \
  crd/prometheusrules.monitoring.coreos.com
kubectl apply -f k8s/06-servicemonitor.yaml
kubectl apply -f k8s/07-alert-rules.yaml
```

The ServiceMonitor selects the `netpulse-backend` Service by its `app` label and scrapes the named `http` port at `/metrics` every 15 seconds. The PrometheusRule alerts when the backend scrape target is down or the HTTP 5xx rate exceeds 0.1 requests per second for one minute.

## Open the UIs

Run each port-forward in a separate terminal and leave those terminals open:

```bash
kubectl -n netpulse port-forward svc/netpulse-backend 8000:8000
```

```bash
kubectl -n monitoring port-forward svc/netpulse-mon-kube-promethe-prometheus 9090:9090
```

```bash
kubectl -n monitoring port-forward svc/netpulse-mon-grafana 3000:80
```

Check the API metrics at <http://localhost:8000/metrics>. In Prometheus, open <http://localhost:9090> and select **Status → Targets**; both `netpulse-backend` pods should be UP. Sign in to Grafana at <http://localhost:3000> with username `admin` and the password stored in `$GRAFANA_ADMIN_PASSWORD`.

## Import the Dashboard

The dashboard file is [netpulse-dashboard.json](../monitoring/netpulse-dashboard.json). The kube-prometheus-stack chart provisions Grafana's Prometheus data source automatically. Import the dashboard once with:

```bash
curl --fail-with-body --user "admin:${GRAFANA_ADMIN_PASSWORD}" \
  --header 'Content-Type: application/json' \
  --data-binary @monitoring/netpulse-dashboard.json \
  http://localhost:3000/api/dashboards/db
```

Open **Dashboards → NetPulse Observability**. Its panels show request rate by route and status, p95 API latency, backend scrape health, HTTP 5xx rate, and container restarts.

## PromQL Reference

Run these expressions in Prometheus's **Graph** page or use them in Grafana panels:

```promql
# Request rate by route and grouped HTTP status
sum(rate(http_requests_total{namespace="netpulse"}[1m])) by (handler, status)

# 95th percentile request latency in seconds
histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{namespace="netpulse"}[5m])) by (le, handler))

# Backend scrape health (1 = up, 0 = down)
up{namespace="netpulse", job="netpulse-backend"}

# Container restarts
kube_pod_container_status_restarts_total{namespace="netpulse"}

# HTTP 5xx error rate
sum(rate(http_requests_total{namespace="netpulse", status="5xx"}[1m]))
```

The instrumentator groups status codes into `2xx`, `4xx`, and `5xx`; it does not use a numeric `500` status label.

## Generate Traffic and Test Alerts

With the backend port-forward still running, send normal requests and then deliberate 500 responses:

```bash
for i in $(seq 1 100); do
  curl -s http://localhost:8000/api/health >/dev/null
  curl -s http://localhost:8000/api/devices >/dev/null
done

for i in $(seq 1 20); do
  curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8000/simulate-error
done
```

The error-rate alert has a two-minute rate window and a one-minute `for` period, so give Prometheus time to scrape and evaluate before expecting the alert to fire. Inspect **Alerts** in Prometheus or Grafana. A firing alert returns to inactive after the error rate falls below its threshold.

To test Kubernetes self-healing, delete one backend pod, not all replicas:

```bash
pod_name=$(kubectl -n netpulse get pods -l app=netpulse-backend \
  -o jsonpath='{.items[0].metadata.name}')
kubectl -n netpulse delete pod "$pod_name"
kubectl -n netpulse get pods -w
```

Kubernetes should create a replacement pod. A port-forward may disconnect if it was attached to the deleted pod; restart that port-forward if needed.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Prometheus target is missing | Confirm the ServiceMonitor exists in `monitoring`, the backend Service is labeled `app=netpulse-backend`, and the Service port is named `http`. |
| Target is DOWN | Check `kubectl -n netpulse get pods,svc,endpoints` and inspect backend logs with `kubectl -n netpulse logs deploy/netpulse-backend`. |
| Dashboard panels are empty | Confirm the port-forwards are still running, check **Status → Targets**, generate API traffic, and use a time range that includes the traffic. First samples may take at least one 15-second scrape interval. |
| 5xx query returns no data | Trigger `/simulate-error`; the metric uses `status="5xx"`, not `status="500"`. |
| Port-forward reports `address already in use` | Stop the other forward or use another local port, such as `9091:9090`. |
| Dashboard import says it already exists | Open the existing dashboard instead of importing it again. |

## Cleanup

Cleanup deletes monitoring resources and stored Prometheus history. Delete the application namespace separately only if you are finished with the NetPulse deployment:

```bash
helm uninstall netpulse-mon -n monitoring
kubectl delete namespace monitoring
kubectl delete namespace netpulse  # Optional: also delete the application and its PVC
```

For a local cluster, stop Minikube when the lab is complete:

```bash
minikube stop
```