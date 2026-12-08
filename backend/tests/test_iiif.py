"""IIIF importer against a local mock IIIF server (no external network)."""

from __future__ import annotations

import io
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from docflow.core.graph import PipelineValidationError
from docflow.core.runs import RunManager
from docflow.main import create_app
from docflow.schemas.pipeline import EdgeSpec, NodeSpec, PipelineSpec
from docflow.schemas.run import NodeStatus, RunStatus

PAGES = 5


def page_jpeg(n: int, width: int = 400) -> bytes:
    img = Image.new("RGB", (400, 560), (235, 228, 210))
    ImageDraw.Draw(img).rectangle([40, 40 + n * 20, 360, 80 + n * 20], fill=(30, 30, 30))
    if width != 400:
        img = img.resize((width, round(560 * width / 400)))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def manifest_v2(base: str) -> dict:
    return {
        "@context": "http://iiif.io/api/presentation/2/context.json",
        "@id": f"{base}/v2/manifest.json",
        "@type": "sc:Manifest",
        "label": "Mock antiphonary (v2)",
        "sequences": [
            {
                "canvases": [
                    {
                        "@id": f"{base}/canvas/{n}",
                        "label": f"fol. {n}r",
                        "images": [
                            {
                                "resource": {
                                    "@id": f"{base}/iiif/page{n}/full/full/0/default.jpg",
                                    "service": {
                                        "@context": "http://iiif.io/api/image/2/context.json",
                                        "@id": f"{base}/iiif/page{n}",
                                    },
                                }
                            }
                        ],
                    }
                    for n in range(1, PAGES + 1)
                ]
            }
        ],
    }


def manifest_v3(base: str) -> dict:
    def canvas(n: int) -> dict:
        body = {"id": f"{base}/static/page{n}.jpg", "type": "Image", "format": "image/jpeg"}
        if n != 2:  # page 2 has no image service: the plain body URL must be used
            body["service"] = [{"id": f"{base}/iiif/page{n}", "type": "ImageService3"}]
        return {
            "id": f"{base}/canvas/{n}",
            "type": "Canvas",
            "label": {"en": [f"Page {n}"]},
            "items": [
                {
                    "type": "AnnotationPage",
                    "items": [{"type": "Annotation", "motivation": "painting", "body": body}],
                }
            ],
        }

    return {
        "@context": "http://iiif.io/api/presentation/3/context.json",
        "id": f"{base}/v3/manifest.json",
        "type": "Manifest",
        "label": {"en": ["Mock manuscript (v3)"]},
        "items": [canvas(n) for n in range(1, PAGES + 1)],
    }


class MockIiif(BaseHTTPRequestHandler):
    requested: list[str] = []

    def log_message(self, *args):  # keep test output clean
        pass

    def _send(self, body: bytes, ctype: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        MockIiif.requested.append(self.path)
        base = f"http://{self.headers['Host']}"
        if self.path == "/v2/manifest.json":
            return self._send(json.dumps(manifest_v2(base)).encode(), "application/json")
        if self.path == "/v3/manifest.json":
            return self._send(json.dumps(manifest_v3(base)).encode(), "application/ld+json")
        if self.path == "/empty.json":
            return self._send(
                b'{"@context": "", "sequences": [{"canvases": []}]}', "application/json"
            )
        if m := re.fullmatch(r"/iiif/page(\d+)/full/(full|max|(\d+),)/0/default\.jpg", self.path):
            width = int(m.group(3)) if m.group(3) else 400
            return self._send(page_jpeg(int(m.group(1)), width), "image/jpeg")
        if m := re.fullmatch(r"/static/page(\d+)\.jpg", self.path):
            return self._send(page_jpeg(int(m.group(1))), "image/jpeg")
        return self._send(b"not found", "text/plain", 404)


@pytest.fixture(scope="module")
def iiif_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockIiif)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def iiif_pipeline(url: str, **config) -> PipelineSpec:
    return PipelineSpec(
        nodes=[
            NodeSpec(id="iiif", plugin="iiif_importer", config={"manifest_url": url, **config}),
            NodeSpec(id="bin", plugin="binarization", config={"method": "otsu"}),
        ],
        edges=[EdgeSpec(source="iiif", source_port="image", target="bin", target_port="image")],
    )


# --------------------------------------------------------------------------- parsing
def test_parse_v2_prefers_image_service(registry):
    mod = type(registry.get("iiif_importer"))
    parse = __import__(mod.__module__, fromlist=["parse_manifest"]).parse_manifest
    pages = parse(manifest_v2("http://x"), max_width=0)
    assert [p.index for p in pages] == [1, 2, 3, 4, 5]
    assert pages[0].label == "fol. 1r"
    assert pages[0].url == "http://x/iiif/page1/full/full/0/default.jpg"
    assert parse(manifest_v2("http://x"), max_width=800)[0].url.endswith("/full/800,/0/default.jpg")


def test_parse_v3_service_and_plain_body(registry):
    module = __import__(type(registry.get("iiif_importer")).__module__, fromlist=["x"])
    pages = module.parse_manifest(manifest_v3("http://x"))
    assert pages[0].url == "http://x/iiif/page1/full/max/0/default.jpg"  # v3 uses "max"
    assert pages[1].url == "http://x/static/page2.jpg"  # no service -> body id
    assert pages[2].label == "Page 3"
    with pytest.raises(ValueError, match="outside"):
        module.select_pages(pages, 9, 0, 50)
    with pytest.raises(ValueError, match="after"):
        module.select_pages(pages, 4, 2, 50)
    assert [p.index for p in module.select_pages(pages, 2, 4, 50)] == [2, 3, 4]
    assert [p.index for p in module.select_pages(pages, 1, 0, 2)] == [1, 2]  # max_pages


def test_non_http_urls_rejected(registry):
    from docflow.core.graph import compile_pipeline

    with pytest.raises(PipelineValidationError, match="http"):
        compile_pipeline(iiif_pipeline("file:///etc/passwd"), registry)


# --------------------------------------------------------------------------- end to end
@pytest.mark.parametrize("version", ["v2", "v3"])
def test_iiif_run_imports_page_range(version, iiif_server, registry, store, batches):
    manager = RunManager(registry, store, batches)
    try:
        view = manager.submit(
            iiif_pipeline(f"{iiif_server}/{version}/manifest.json", start_page=2, end_page=4),
            batch_id=None,
        )
        run = manager.wait(view.id, timeout=60)
    finally:
        manager.shutdown()
    assert run.status == RunStatus.COMPLETED, run.error
    assert [i.filename for i in run.items] == (
        ["0002_fol_2r.jpg", "0003_fol_3r.jpg", "0004_fol_4r.jpg"]
        if version == "v2"
        else ["0002_Page_2.jpg", "0003_Page_3.jpg", "0004_Page_4.jpg"]
    )
    for item in run.items:
        assert {s.status for s in item.nodes.values()} == {NodeStatus.DONE}
        page = store.get_value(item.nodes["iiif"].outputs["image"].id)
        assert page.mode == "RGB" and page.size == (400, 560)


def test_iiif_max_width_requests_scaled_images(iiif_server, registry, store, batches):
    manager = RunManager(registry, store, batches)
    try:
        view = manager.submit(
            iiif_pipeline(f"{iiif_server}/v2/manifest.json", end_page=1, max_width=200), None
        )
        run = manager.wait(view.id, timeout=60)
    finally:
        manager.shutdown()
    page = store.get_value(run.items[0].nodes["iiif"].outputs["image"].id)
    assert page.size == (200, 280)
    assert any(p.endswith("/full/200,/0/default.jpg") for p in MockIiif.requested)


def test_iiif_errors_fail_the_run_cleanly(iiif_server, registry, store, batches):
    manager = RunManager(registry, store, batches)
    try:
        for url in (f"{iiif_server}/empty.json", f"{iiif_server}/missing.json"):
            run = manager.wait(manager.submit(iiif_pipeline(url), None).id, timeout=60)
            assert run.status == RunStatus.FAILED
            assert run.error and run.items == []
    finally:
        manager.shutdown()


def test_iiif_via_api_without_batch(iiif_server, settings):
    with TestClient(create_app(settings)) as client:
        catalog = client.get("/api/plugins").json()
        manifest = next(p for p in catalog["plugins"] if p["id"] == "iiif_importer")
        assert manifest["provides_batch"] is True and manifest["inputs"] == []

        spec = iiif_pipeline(f"{iiif_server}/v3/manifest.json", end_page=2).model_dump()
        run = client.post("/api/runs", json={"pipeline": spec}).json()
        for _ in range(300):
            run = client.get(f"/api/runs/{run['id']}").json()
            if run["status"] in ("completed", "failed"):
                break
        assert run["status"] == "completed"
        assert len(run["items"]) == 2 and run["batch_id"]

        # without a provider node a batch is still required
        no_source = PipelineSpec(nodes=[NodeSpec(id="l", plugin="image_loader")]).model_dump()
        assert client.post("/api/runs", json={"pipeline": no_source}).status_code == 422


def test_only_one_batch_provider_allowed(registry):
    from docflow.core.graph import compile_pipeline

    spec = iiif_pipeline("https://example.org/m.json")
    spec.nodes.append(NodeSpec(id="iiif2", plugin="iiif_importer", config={}))
    with pytest.raises(PipelineValidationError, match="Only one batch"):
        compile_pipeline(spec, registry)
