import time

import pytest
from fastapi.testclient import TestClient

from docflow.main import create_app

from .conftest import encode, linear_pipeline, make_page


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def upload(client, n=2):
    files = [("files", (f"p{i}.png", encode(make_page()), "image/png")) for i in range(n)]
    resp = client.post("/api/batches", files=files)
    assert resp.status_code == 201, resp.text
    return resp.json()


def wait_for(client, run_id, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] in ("completed", "failed"):
            return run
        time.sleep(0.05)
    raise AssertionError("run did not finish")


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_plugin_catalog(client):
    body = client.get("/api/plugins").json()
    ids = {p["id"] for p in body["plugins"]}
    assert {"image_loader", "binarization", "ai_segmentation", "rgb_png_converter"} <= ids
    types = {t["id"]: t for t in body["port_types"]}
    assert types["IMAGE_RGB"]["parent"] == "IMAGE"
    assert body["errors"] == []


def test_upload_rejects_non_images(client):
    resp = client.post("/api/batches", files=[("files", ("x.txt", b"hello", "text/plain"))])
    assert resp.status_code == 422


def test_validate_endpoint(client):
    ok = client.post("/api/pipelines/validate", json=linear_pipeline().model_dump()).json()
    assert ok == {"valid": True, "issues": [], "order": ["load", "rgb", "bin"]}
    bad = linear_pipeline(threshold=300).model_dump()
    assert client.post("/api/pipelines/validate", json=bad).json()["valid"] is False


def test_end_to_end_run_and_artifacts(client):
    batch = upload(client)
    resp = client.post(
        "/api/runs", json={"pipeline": linear_pipeline().model_dump(), "batch_id": batch["id"]}
    )
    assert resp.status_code == 202, resp.text
    run = wait_for(client, resp.json()["id"])
    assert run["status"] == "completed"
    assert run["node_summary"]["bin"] == {
        "status": "done",
        "done": 2,
        "total": 2,
        "failed": 0,
        "awaiting": 0,
    }

    ref = run["items"][0]["nodes"]["bin"]["outputs"]["image"]
    raw = client.get(f"/api/artifacts/{ref['id']}")
    assert raw.status_code == 200 and raw.headers["content-type"] == "image/png"
    preview = client.get(f"/api/artifacts/{ref['id']}/preview?size=32")
    assert preview.status_code == 200
    stats = run["items"][0]["nodes"]["bin"]["outputs"]["stats"]
    assert client.get(f"/api/artifacts/{stats['id']}").json()["threshold"] == 128


def test_invalid_run_returns_issues(client):
    batch = upload(client, 1)
    resp = client.post(
        "/api/runs",
        json={"pipeline": linear_pipeline(threshold=-1).model_dump(), "batch_id": batch["id"]},
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["issues"][0]["node_id"] == "bin"


def test_unknown_batch_and_artifact(client):
    resp = client.post(
        "/api/runs", json={"pipeline": linear_pipeline().model_dump(), "batch_id": "nope"}
    )
    assert resp.status_code == 404
    assert client.get("/api/artifacts/../../etc/passwd").status_code == 404
    assert client.get("/api/artifacts/" + "0" * 40).status_code == 404
