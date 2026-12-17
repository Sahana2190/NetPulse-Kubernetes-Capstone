import asyncio

import poller


class FakeResponse:
    def raise_for_status(self):
        return None


class FakeClient:
    def __init__(self):
        self.posts = []

    async def post(self, path, json):
        self.posts.append((path, json))
        return FakeResponse()


def test_poll_device_posts_system_and_interface_metrics(monkeypatch):
    async def read_metric(device, name, oid, unit):
        return {"name": name, "value": 100, "unit": unit}

    async def read_interfaces(device):
        return [{"name": "interface_in_octets_2", "value": 2048, "unit": "bytes"}]

    monkeypatch.setattr(poller, "read_system_metric", read_metric)
    monkeypatch.setattr(poller, "read_interface_metrics", read_interfaces)
    client = FakeClient()

    asyncio.run(poller.poll_device(client, {"id": 7, "name": "edge-01"}))

    assert [payload["name"] for _, payload in client.posts[:3]] == [
        "system_uptime",
        "interface_count",
        "interface_in_octets_2",
    ]
    assert client.posts[-1] == ("/api/devices/7/status", {"status": "online"})


def test_poll_device_marks_offline_when_every_request_fails(monkeypatch):
    async def fail(*args):
        raise RuntimeError("timeout")

    monkeypatch.setattr(poller, "read_system_metric", fail)
    monkeypatch.setattr(poller, "read_interface_metrics", fail)
    client = FakeClient()

    asyncio.run(poller.poll_device(client, {"id": 7, "name": "edge-01"}))

    assert client.posts == [("/api/devices/7/status", {"status": "offline"})]
