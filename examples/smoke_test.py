"""End-to-end check against a *running* docflow stack (standard library only).

    python3 examples/smoke_test.py                       # http://localhost:8000
    python3 examples/smoke_test.py http://localhost:8080  # through the nginx frontend
    make e2e URL=http://localhost:8080

For every bundled example workflow it creates a batch from the sample images, runs it, waits
for completion and checks that every node finished for every image and that every image
artifact is a decodable PNG preview. Interactive (human-in-the-loop) pauses are answered by
re-submitting the proposed mask, exercising the full pause/resume API. Exits non-zero on the
first failure.
"""

from __future__ import annotations

import json
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def call(method: str, path: str, body: dict | None = None) -> bytes:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{BASE}/api{path}", data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"FAIL {method} {path}: {exc.code} {exc.read().decode()[:300]}") from None


def get_json(path: str, method: str = "GET", body: dict | None = None):
    return json.loads(call(method, path, body))


def post_files(path: str, files: dict[str, bytes]) -> dict:
    """multipart/form-data POST using only the standard library."""
    boundary = uuid.uuid4().hex
    body = b""
    for name, data in files.items():
        body += (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; '
                f'filename="{name}.png"\r\nContent-Type: image/png\r\n\r\n'
            ).encode()
            + data
            + b"\r\n"
        )
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{BASE}/api{path}", data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"FAIL POST {path}: {exc.code} {exc.read().decode()[:300]}") from None


def answer_interactions(run: dict) -> int:
    """Act as the user: confirm every paused editor with its proposed mask unchanged."""
    answered = 0
    for item in run["items"]:
        for node_id, state in item["nodes"].items():
            if state["status"] != "awaiting_user_input":
                continue
            payload = state["interaction"]["payload"]
            fields = {
                name: call("GET", f"/artifacts/{payload[name]['id']}")
                for name in state["interaction"]["response_ports"]
            }
            post_files(f"/runs/{run['id']}/items/{item['item_id']}/nodes/{node_id}/input", fields)
            answered += 1
    return answered


def png_size(data: bytes) -> tuple[int, int]:
    if not data.startswith(PNG_SIGNATURE):
        raise SystemExit("FAIL preview is not a PNG")
    return struct.unpack(">II", data[16:24])


def main() -> None:
    health = get_json("/health")
    print(f"✓ API {BASE} is up (v{health['version']})")

    catalog = get_json("/examples")
    workflows, samples = catalog["workflows"], catalog["sample_images"]
    if len(workflows) < 2 or not samples:
        raise SystemExit("FAIL expected >= 2 workflows and some sample images")
    print(f"✓ {len(workflows)} example workflows, {len(samples)} sample images")

    batch = get_json("/examples/sample-batch", "POST")
    print(f"✓ sample batch {batch['id'][:8]} with {len(batch['items'])} images")

    for workflow in workflows:
        started = time.monotonic()
        run = get_json("/runs", "POST", {"pipeline": workflow["pipeline"], "batch_id": batch["id"]})
        answered = 0
        while run["status"] in ("queued", "running", "awaiting_input"):
            if time.monotonic() - started > 300:
                raise SystemExit(f"FAIL {workflow['id']}: timed out")
            if run["status"] == "awaiting_input":
                answered += answer_interactions(run)
            time.sleep(0.25)
            run = get_json(f"/runs/{run['id']}")
        if run["status"] != "completed":
            errors = {
                f"{item['filename']}/{node}": state["error"]
                for item in run["items"]
                for node, state in item["nodes"].items()
                if state["error"]
            }
            raise SystemExit(f"FAIL {workflow['id']}: {run['status']} {errors}")

        previews = 0
        for item in run["items"]:
            for node, state in item["nodes"].items():
                if state["status"] not in ("done", "cached"):
                    raise SystemExit(f"FAIL {workflow['id']} {item['filename']}/{node}")
                for ref in state["outputs"].values():
                    if ref["media_type"].startswith("image/"):
                        w, h = png_size(call("GET", f"/artifacts/{ref['id']}/preview?size=128"))
                        if not (0 < w <= 128 and 0 < h <= 128):
                            raise SystemExit(f"FAIL bad preview size {w}x{h}")
                        previews += 1
                    elif ref["media_type"] == "application/json":
                        json.loads(call("GET", f"/artifacts/{ref['id']}"))
                    elif ref["media_type"] == "application/zip":
                        if not call("GET", f"/artifacts/{ref['id']}").startswith(b"PK"):
                            raise SystemExit("FAIL zip artifact is not a zip")
                    else:
                        call("GET", f"/artifacts/{ref['id']}")
        nodes = len(run["order"])
        elapsed = time.monotonic() - started
        hitl = f", {answered} human-in-the-loop pauses resumed" if answered else ""
        print(
            f"✓ {workflow['name']}: {nodes} nodes x {len(run['items'])} images completed, "
            f"{previews} image artifacts verified{hitl} ({elapsed:.1f}s)"
        )
        for node_id in run["order"]:
            outputs = run["items"][0]["nodes"][node_id]["outputs"]
            if any(r["port_type"] == "ARCHIVE_ZIP" for r in outputs.values()):
                archive = call("GET", f"/runs/{run['id']}/nodes/{node_id}/download")
                if not archive.startswith(b"PK"):
                    raise SystemExit("FAIL download-all is not a zip")
                print(f"  ✓ download-all for '{node_id}': {len(archive) / 1e6:.1f} MB zip")
    print("All end-to-end checks passed.")


if __name__ == "__main__":
    main()
