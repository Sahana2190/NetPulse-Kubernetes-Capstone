def test_health_reports_database(client):
    for path in ("/health", "/api/health"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json()["database"] == "connected"


def test_device_lifecycle_and_metric_collection(client):
    created = client.post("/api/devices", json={"name": "core-01", "host": "192.0.2.10", "site": "Lab"})
    assert created.status_code == 201
    device = created.json()
    assert device["status"] == "unknown"

    metric = client.post(
        f"/api/devices/{device['id']}/metrics",
        json={"name": "system_uptime", "value": 3600, "unit": "seconds"},
    )
    assert metric.status_code == 201
    assert metric.json()["value"] == 3600
    assert client.get("/api/devices").json()[0]["status"] == "online"
    assert client.get("/api/metrics", params={"device_id": device["id"]}).json()[0]["name"] == "system_uptime"
    assert client.post(f"/api/devices/{device['id']}/status", json={"status": "offline"}).json()["status"] == "offline"

    assert client.delete(f"/api/devices/{device['id']}").status_code == 204
    assert client.get("/api/devices").json() == []


def test_duplicate_device_name_is_rejected(client):
    payload = {"name": "edge-01", "host": "192.0.2.20"}
    assert client.post("/api/devices", json=payload).status_code == 201
    assert client.post("/api/devices", json=payload).status_code == 409
