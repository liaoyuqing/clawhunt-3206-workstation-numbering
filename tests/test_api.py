"""End-to-end API tests via FastAPI TestClient."""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    url = "sqlite+pysqlite:///" + str(tmp_path / "api.db")
    engine = create_engine(url, connect_args={"check_same_thread": False})
    app = create_app(engine)
    return TestClient(app)


def _ids():
    return {"org_id": str(uuid.uuid4()), "site_id": str(uuid.uuid4()), "space_unit_id": str(uuid.uuid4())}


def test_post_invalid_code_returns_422(client):
    payload = {**_ids(), "code": "3F-A01-7"}
    resp = client.post("/api/v1/workstations", json=payload)
    assert resp.status_code == 422, resp.text


def test_post_valid_code_returns_201(client):
    payload = {**_ids(), "code": "3F-A01-07"}
    resp = client.post("/api/v1/workstations", json=payload)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["code"] == "3F-A01-07"
    assert body["floor_no"] == 3 and body["seq"] == 7


def test_post_duplicate_returns_409(client):
    payload = {**_ids(), "code": "3F-A01-07"}
    assert client.post("/api/v1/workstations", json=payload).status_code == 201
    assert client.post("/api/v1/workstations", json=payload).status_code == 409


def test_batch_endpoint_generates_eight(client):
    payload = {**_ids(), "floor_no": 3, "unit_code": "A01", "count": 8}
    resp = client.post("/api/v1/workstations/batch", json=payload)
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["created"] == 8 and body["existed"] == 0
    assert body["codes"] == ["3F-A01-{:02d}".format(i) for i in range(1, 9)]


def test_batch_endpoint_is_idempotent(client):
    payload = {**_ids(), "floor_no": 3, "unit_code": "A01", "count": 8}
    client.post("/api/v1/workstations/batch", json=payload)
    second = client.post("/api/v1/workstations/batch", json=payload).json()
    assert second["created"] == 0 and second["existed"] == 8
    listed = client.get("/api/v1/workstations", params={"space_unit_id": payload["space_unit_id"]}).json()
    assert len(listed) == 8
