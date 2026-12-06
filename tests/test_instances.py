"""
Tests for the Compute API. Uses an isolated SQLite file for testing so
tests don't depend on Postgres being up, and don't pollute dev data.
"""
import os

os.environ["DATABASE_URL"] = "sqlite:///./test_compute_api.db"
os.environ.setdefault("API_KEY", "dev-only-insecure-key")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)
AUTH_HEADERS = {"X-API-Key": os.environ["API_KEY"]}


def test_health():
    # Health check is intentionally public (no API key needed) so
    # orchestrators/load balancers can probe it without credentials.
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_create_instance_requires_api_key():
    resp = client.post(
        "/instances",
        json={"label": "no-auth", "region": "ap-south-1", "plan": "nanode-1gb"},
    )
    assert resp.status_code == 401


def test_create_instance_rejects_wrong_api_key():
    resp = client.post(
        "/instances",
        json={"label": "wrong-auth", "region": "ap-south-1", "plan": "nanode-1gb"},
        headers={"X-API-Key": "not-the-real-key"},
    )
    assert resp.status_code == 401


def test_create_instance():
    resp = client.post(
        "/instances",
        json={"label": "web-1", "region": "ap-south-1", "plan": "nanode-1gb"},
        headers=AUTH_HEADERS,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["label"] == "web-1"
    assert body["status"] == "running"
    assert body["ip_address"]


def test_create_instance_rejects_unknown_region():
    resp = client.post(
        "/instances",
        json={"label": "bad", "region": "mars-1", "plan": "nanode-1gb"},
        headers=AUTH_HEADERS,
    )
    assert resp.status_code == 400


def test_list_and_get_instance():
    create_resp = client.post(
        "/instances",
        json={"label": "db-1", "region": "us-east-1", "plan": "linode-2gb"},
        headers=AUTH_HEADERS,
    )
    instance_id = create_resp.json()["id"]

    list_resp = client.get("/instances", headers=AUTH_HEADERS)
    assert list_resp.status_code == 200
    assert any(i["id"] == instance_id for i in list_resp.json())

    get_resp = client.get(f"/instances/{instance_id}", headers=AUTH_HEADERS)
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == instance_id


def test_update_and_delete_instance():
    create_resp = client.post(
        "/instances",
        json={"label": "cache-1", "region": "eu-west-1", "plan": "linode-4gb"},
        headers=AUTH_HEADERS,
    )
    instance_id = create_resp.json()["id"]

    patch_resp = client.patch(
        f"/instances/{instance_id}",
        json={"label": "cache-1-renamed"},
        headers=AUTH_HEADERS,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["label"] == "cache-1-renamed"

    delete_resp = client.delete(f"/instances/{instance_id}", headers=AUTH_HEADERS)
    assert delete_resp.status_code == 204

    get_resp = client.get(f"/instances/{instance_id}", headers=AUTH_HEADERS)
    assert get_resp.status_code == 404


def teardown_module(module):
    for f in ("test_compute_api.db",):
        if os.path.exists(f):
            os.remove(f)
