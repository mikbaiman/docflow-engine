"""End-to-end check against a *running* docflow stack (standard library only).

    python3 examples/smoke_test.py                       # http://localhost:8000
    python3 examples/smoke_test.py http://localhost:8080  # through the nginx frontend
    make e2e URL=http://localhost:8080

For every bundled example workflow it creates a batch from the sample images, runs it, waits
for completion and checks that every node finished for every image and that every image
artifact is a decodable PNG preview. Exits non-zero on the first failure.
"""

from __future__ import annotations

import json
import struct
import sys
import time
import urllib.error
import urllib.request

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
        while run["status"] in ("queued", "running"):
            if time.monotonic() - started > 300:
                raise SystemExit(f"FAIL {workflow['id']}: timed out")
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
                    else:
                        json.loads(call("GET", f"/artifacts/{ref['id']}"))
        nodes = len(run["order"])
        elapsed = time.monotonic() - started
        print(
            f"✓ {workflow['name']}: {nodes} nodes x {len(run['items'])} images completed, "
            f"{previews} image artifacts verified ({elapsed:.1f}s)"
        )
    print("All end-to-end checks passed.")


if __name__ == "__main__":
    main()
