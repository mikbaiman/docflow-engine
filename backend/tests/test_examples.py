"""Integration tests: both bundled example workflows over every synthetic sample image."""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from docflow.core.examples import ExampleService
from docflow.core.graph import compile_pipeline
from docflow.core.runs import RunManager
from docflow.main import create_app
from docflow.schemas.examples import ExampleWorkflow
from docflow.schemas.run import NodeStatus, RunStatus

from .conftest import EXAMPLES_DIR

WORKFLOW_FILES = sorted((EXAMPLES_DIR / "workflows").glob("*.json"))
EXPECTED_SAMPLES = {
    "score_page_01.png": ("PNG", "RGB"),
    "manuscript_uneven_lighting.png": ("PNG", "RGB"),
    "clean_typed_document.jpg": ("JPEG", "RGB"),
    "chant_fragment.tif": ("TIFF", "L"),
}


def load_workflow(stem: str) -> ExampleWorkflow:
    path = next(p for p in WORKFLOW_FILES if stem in p.name)
    return ExampleWorkflow.model_validate_json(path.read_text())


# --------------------------------------------------------------------------- samples
def test_generator_produces_expected_formats(samples_dir: Path):
    for name, (fmt, mode) in EXPECTED_SAMPLES.items():
        with Image.open(samples_dir / name) as img:
            assert (img.format, img.mode) == (fmt, mode), name
            assert min(img.size) >= 400


def test_generator_is_deterministic(samples_dir: Path, tmp_path: Path):
    ExampleService(EXAMPLES_DIR, tmp_path, batches=None).seed_samples()  # type: ignore[arg-type]
    for name in EXPECTED_SAMPLES:
        if name.endswith(".jpg"):
            continue  # JPEG encoder output may vary across libjpeg builds
        assert (tmp_path / name).read_bytes() == (samples_dir / name).read_bytes(), name


def test_uneven_lighting_page_is_actually_uneven(samples_dir: Path):
    gray = np.asarray(Image.open(samples_dir / "manuscript_uneven_lighting.png").convert("L"))
    h, w = gray.shape
    top_left = np.median(gray[: h // 4, : w // 4])
    bottom_right = np.median(gray[3 * h // 4 :, 3 * w // 4 :])
    assert top_left - bottom_right > 80


# --------------------------------------------------------------------------- workflows
def test_example_workflows_are_valid(registry):
    assert len(WORKFLOW_FILES) >= 2
    for path in WORKFLOW_FILES:
        raw = json.loads(path.read_text())
        workflow = ExampleWorkflow.model_validate(raw)
        compiled = compile_pipeline(workflow.pipeline, registry)  # raises on any issue
        assert compiled.order[0] == "loader"


@pytest.fixture
def run_workflow(registry, store, batches, samples_dir):
    examples = ExampleService(EXAMPLES_DIR, samples_dir, batches)
    manager = RunManager(registry, store, batches, max_workers=2)

    def _run(stem: str):
        batch = examples.sample_batch()
        view = manager.submit(load_workflow(stem).pipeline, batch.id)
        return batch, manager.wait(view.id, timeout=120)

    yield _run
    manager.shutdown()


def assert_binary(store, ref, size):
    img = store.get_value(ref.id)
    assert img.mode == "L" and img.size == size
    assert set(np.unique(np.asarray(img)).tolist()) <= {0, 255}


def test_classic_binarization_workflow(run_workflow, store):
    batch, run = run_workflow("classic")
    assert run.status == RunStatus.COMPLETED
    assert len(run.items) == len(EXPECTED_SAMPLES) == len(batch.items)
    for item, source in zip(run.items, batch.items, strict=True):
        size = (source.width, source.height)
        nodes = item.nodes
        assert all(s.status == NodeStatus.DONE for s in nodes.values()), item.filename
        rgb = store.get_value(nodes["rgb"].outputs["image"].id)
        assert rgb.mode == "RGB" and rgb.size == size
        assert_binary(store, nodes["binarize_otsu"].outputs["image"], size)
        stats = store.get_value(nodes["binarize_otsu"].outputs["stats"].id)
        assert stats["method"] == "otsu"
        assert 0.0 < stats["foreground_ratio"] < 0.6  # ink, not an all-black/all-white page


def test_branched_comparison_workflow(run_workflow, store):
    batch, run = run_workflow("branched")
    assert run.status == RunStatus.COMPLETED
    assert set(run.order) == {"loader", "rgb", "binarize_global", "binarize_otsu", "segment"}
    for item, source in zip(run.items, batch.items, strict=True):
        size = (source.width, source.height)
        nodes = item.nodes
        assert {s.status for s in nodes.values()} == {NodeStatus.DONE}, item.filename

        assert_binary(store, nodes["binarize_global"].outputs["image"], size)
        assert_binary(store, nodes["binarize_otsu"].outputs["image"], size)
        g_stats = store.get_value(nodes["binarize_global"].outputs["stats"].id)
        o_stats = store.get_value(nodes["binarize_otsu"].outputs["stats"].id)
        assert g_stats["threshold"] == 110 and g_stats["method"] == "global"
        assert o_stats["method"] == "otsu"

        mask = store.get_value(nodes["segment"].outputs["mask"].id)
        assert mask.size == size and set(np.unique(np.asarray(mask)).tolist()) <= {0, 1}
        assert 0.0 < np.asarray(mask).mean() < 0.6
        overlay = store.get_value(nodes["segment"].outputs["overlay"].id)
        assert overlay.mode == "RGB" and overlay.size == size

    # On the unevenly lit page the two global thresholds disagree visibly.
    item = next(i for i in run.items if i.filename == "manuscript_uneven_lighting.png")
    g_ref = item.nodes["binarize_global"].outputs["image"]
    o_ref = item.nodes["binarize_otsu"].outputs["image"]
    assert g_ref.id != o_ref.id
    g = np.asarray(store.get_value(g_ref.id)) == 0
    o = np.asarray(store.get_value(o_ref.id)) == 0
    assert abs(g.mean() - o.mean()) > 0.05


def test_rgb_step_is_shared_between_workflows(run_workflow):
    """The common prefix (loader -> rgb) is computed once and reused from the step cache."""
    run_workflow("classic")
    _, second = run_workflow("branched")
    for item in second.items:
        assert item.nodes["loader"].status == NodeStatus.CACHED
        assert item.nodes["rgb"].status == NodeStatus.CACHED


# --------------------------------------------------------------------------- API
def test_examples_api_end_to_end(settings):
    with TestClient(create_app(settings)) as client:
        catalog = client.get("/api/examples").json()
        assert [w["id"] for w in catalog["workflows"]] == [
            "classic-binarization",
            "branched-comparison",
        ]
        assert {s["filename"] for s in catalog["sample_images"]} == set(EXPECTED_SAMPLES)

        batch = client.post("/api/examples/sample-batch")
        assert batch.status_code == 201
        batch_id = batch.json()["id"]

        for workflow in catalog["workflows"]:
            run = client.post(
                "/api/runs", json={"pipeline": workflow["pipeline"], "batch_id": batch_id}
            ).json()
            deadline = time.monotonic() + 120
            while run["status"] in ("queued", "running") and time.monotonic() < deadline:
                time.sleep(0.1)
                run = client.get(f"/api/runs/{run['id']}").json()
            assert run["status"] == "completed", workflow["id"]
            for node_id, summary in run["node_summary"].items():
                assert summary["done"] == len(EXPECTED_SAMPLES), node_id
            # every image artifact renders as a browser preview
            for item in run["items"]:
                for state in item["nodes"].values():
                    for ref in state["outputs"].values():
                        if ref["media_type"].startswith("image/"):
                            resp = client.get(f"/api/artifacts/{ref['id']}/preview?size=64")
                            assert resp.status_code == 200


def test_sample_batch_404_when_no_samples(settings, tmp_path):
    settings.samples_dir = tmp_path / "empty"
    with TestClient(create_app(settings)) as client:
        resp = client.post("/api/examples/sample-batch")
        assert resp.status_code == 404
        assert "make seed-examples" in resp.json()["detail"]


def test_startup_seeds_missing_samples(settings, tmp_path):
    settings.samples_dir = tmp_path / "seeded"
    settings.seed_examples = True
    with TestClient(create_app(settings)) as client:
        names = {s["filename"] for s in client.get("/api/examples").json()["sample_images"]}
    assert names == set(EXPECTED_SAMPLES)
