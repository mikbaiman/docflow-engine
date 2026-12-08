"""Human-in-the-loop: pause at interactive nodes, keep independent branches running, resume."""

from __future__ import annotations

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from docflow.core.executor import PipelineExecutor
from docflow.core.graph import compile_pipeline
from docflow.core.registry import PluginError, PluginRegistry
from docflow.core.runs import InteractionError, RunManager
from docflow.main import create_app
from docflow.schemas.pipeline import EdgeSpec, NodeSpec, PipelineSpec
from docflow.schemas.run import NodeStatus, RunStatus

from .conftest import encode, make_page


def e(s, t, sp="image", tp="image"):
    return EdgeSpec(source=s, source_port=sp, target=t, target_port=tp)


def hitl_pipeline(auto_accept: bool = False) -> PipelineSpec:
    """loader -> rgb -> seg -> refine -> glyphs ;  rgb -> bin (independent branch)."""
    return PipelineSpec(
        nodes=[
            NodeSpec(id="load", plugin="image_loader"),
            NodeSpec(id="rgb", plugin="rgb_png_converter"),
            NodeSpec(id="seg", plugin="ai_segmentation", config={"inference_size": 128}),
            NodeSpec(
                id="refine", plugin="interactive_mask_refiner", config={"auto_accept": auto_accept}
            ),
            NodeSpec(id="glyphs", plugin="glyph_extractor"),
            NodeSpec(id="bin", plugin="binarization"),
        ],
        edges=[
            e("load", "rgb"),
            e("rgb", "seg"),
            e("rgb", "refine"),
            e("seg", "refine", sp="mask", tp="mask"),
            e("refine", "glyphs", sp="mask", tp="mask"),
            e("rgb", "glyphs"),
            e("rgb", "bin"),
        ],
    )


def painted_mask(size, box) -> bytes:
    """What the browser editor submits: RGBA PNG, painted pixels opaque."""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    img.paste((245, 158, 11, 255), (x0, y0, x1, y1))
    return encode(img)


@pytest.fixture
def manager(registry, store, batches):
    m = RunManager(registry, store, batches, max_workers=2)
    yield m
    m.shutdown()


# --------------------------------------------------------------------------- executor
def test_executor_pauses_branch_but_runs_independent_nodes(registry, store, batches, batch):
    compiled = compile_pipeline(hitl_pipeline(), registry)
    item = batches.source_items(batch)[0]
    states = PipelineExecutor(registry, store).run_item(compiled, item, run_id="r")

    assert states["refine"].status == NodeStatus.AWAITING_USER_INPUT
    assert states["glyphs"].status == NodeStatus.PENDING  # blocked downstream
    assert states["bin"].status == NodeStatus.DONE  # independent branch kept going
    req = states["refine"].interaction
    assert req.kind == "mask_editor" and req.response_ports == ["mask"]
    assert set(req.payload) == {"image", "mask"}
    initial = store.get_value(req.payload["mask"].id)
    assert initial.size == (120, 80) and set(np.unique(np.asarray(initial))) <= {0, 1}


def test_executor_resume_finishes_branch(registry, store, batches, batch):
    executor = PipelineExecutor(registry, store)
    compiled = compile_pipeline(hitl_pipeline(), registry)
    item = batches.source_items(batch)[0]
    paused = executor.run_item(compiled, item, run_id="r")

    user_mask = Image.new("L", (120, 80), 0)
    user_mask.paste(1, (10, 10, 30, 30))
    user_mask.paste(1, (60, 40, 90, 60))
    resumed = executor.run_item(
        compiled, item, run_id="r", states=paused, user_inputs={"refine": {"mask": user_mask}}
    )
    assert resumed["refine"].status == resumed["glyphs"].status == NodeStatus.DONE
    assert resumed["bin"] is paused["bin"]  # finished nodes are not touched
    data = store.get_value(resumed["glyphs"].outputs["data"].id)
    assert data["count"] == 2
    assert [(g["x"], g["y"], g["width"], g["height"]) for g in data["glyphs"]] == [
        (10, 10, 20, 20),
        (60, 40, 30, 20),
    ]


def test_auto_accept_skips_the_pause(registry, store, batches, batch):
    compiled = compile_pipeline(hitl_pipeline(auto_accept=True), registry)
    item = batches.source_items(batch)[0]
    states = PipelineExecutor(registry, store).run_item(compiled, item, run_id="r")
    assert {s.status for s in states.values()} == {NodeStatus.DONE}
    seg = store.get_value(states["seg"].outputs["mask"].id)
    refined = store.get_value(states["refine"].outputs["mask"].id)
    assert np.array_equal(np.asarray(seg), np.asarray(refined))


def test_upstream_cache_reused_after_pause(registry, store, batches, batch):
    """Re-running a paused pipeline recomputes nothing upstream of the interactive node."""
    executor = PipelineExecutor(registry, store)
    compiled = compile_pipeline(hitl_pipeline(), registry)
    item = batches.source_items(batch)[0]
    executor.run_item(compiled, item, run_id="r1")
    again = executor.run_item(compiled, item, run_id="r2")
    for node in ("load", "rgb", "seg", "bin"):
        assert again[node].status == NodeStatus.CACHED
    assert again["refine"].status == NodeStatus.AWAITING_USER_INPUT


# --------------------------------------------------------------------------- run manager
def test_run_manager_pause_and_resume_each_item(manager, batch):
    view = manager.submit(hitl_pipeline(), batch.id)
    run = manager.wait(view.id, timeout=60)
    assert run.status == RunStatus.AWAITING_INPUT
    assert run.finished_at is None
    assert run.node_summary["refine"].status == NodeStatus.AWAITING_USER_INPUT
    assert run.node_summary["refine"].awaiting == 3
    assert run.node_summary["bin"].done == 3

    for i, item in enumerate(run.items):
        manager.resume(
            view.id, item.item_id, "refine", {"mask": painted_mask((120, 80), (5, 5, 25, 25))}
        )
        run = manager.wait(view.id, timeout=60)
        expected = RunStatus.COMPLETED if i == len(run.items) - 1 else RunStatus.AWAITING_INPUT
        assert run.status == expected
        # identical pages + identical masks are served from the step cache
        assert run.items[i].nodes["glyphs"].status in (NodeStatus.DONE, NodeStatus.CACHED)
    assert run.finished_at is not None


def test_resume_rejects_invalid_submissions(manager, batch):
    view = manager.submit(hitl_pipeline(), batch.id)
    run = manager.wait(view.id, timeout=60)
    item = run.items[0].item_id
    with pytest.raises(InteractionError, match="not awaiting"):
        manager.resume(view.id, item, "bin", {"mask": b""})
    with pytest.raises(InteractionError, match="missing"):
        manager.resume(view.id, item, "refine", {})
    with pytest.raises(InteractionError, match="unexpected"):
        manager.resume(view.id, item, "refine", {"mask": b"x", "extra": b"y"})
    with pytest.raises(InteractionError, match="cannot decode"):
        manager.resume(view.id, item, "refine", {"mask": b"not a png"})
    # a valid submission is accepted exactly once
    manager.resume(view.id, item, "refine", {"mask": painted_mask((120, 80), (0, 0, 9, 9))})
    with pytest.raises(InteractionError, match="not awaiting"):
        manager.resume(view.id, item, "refine", {"mask": painted_mask((120, 80), (0, 0, 9, 9))})
    manager.wait(view.id, timeout=60)


def test_wrong_mask_size_fails_only_that_item(manager, batch):
    view = manager.submit(hitl_pipeline(), batch.id)
    run = manager.wait(view.id, timeout=60)
    manager.resume(
        view.id, run.items[0].item_id, "refine", {"mask": painted_mask((10, 10), (0, 0, 5, 5))}
    )
    run = manager.wait(view.id, timeout=60)
    assert run.items[0].nodes["refine"].status == NodeStatus.FAILED
    assert "expected (120, 80)" in run.items[0].nodes["refine"].error
    assert run.items[0].nodes["glyphs"].status == NodeStatus.SKIPPED
    assert run.status == RunStatus.AWAITING_INPUT  # other items still wait


def test_paused_run_survives_restart(registry, store, batches, batch):
    first = RunManager(registry, store, batches)
    view = first.submit(hitl_pipeline(), batch.id)
    run = first.wait(view.id, timeout=60)
    first.shutdown()

    second = RunManager(registry, store, batches)  # e.g. after a server restart
    try:
        second.resume(
            view.id, run.items[0].item_id, "refine", {"mask": painted_mask((120, 80), (1, 1, 8, 8))}
        )
        resumed = second.wait(view.id, timeout=60)
        assert resumed.items[0].nodes["glyphs"].status == NodeStatus.DONE
    finally:
        second.shutdown()


# --------------------------------------------------------------------------- registry
def test_interactive_plugins_must_declare_editor_contract(tmp_path):
    (tmp_path / "bad.py").write_text(
        "from docflow.core import BaseProcessor, Port, PortType\n"
        "class Bad(BaseProcessor):\n"
        "    id = 'bad'; name = 'Bad'; interactive = True; cacheable = False\n"
        "    outputs = [Port('x', PortType.JSON_DATA)]\n"
        "    def process(self, inputs, config, context): return {}\n"
    )
    reg = PluginRegistry([tmp_path]).discover()
    assert reg.ids() == [] and "interaction_kind" in reg.errors[0].error
    assert issubclass(PluginError, Exception)


# --------------------------------------------------------------------------- API
def test_api_pause_and_resume(settings):
    with TestClient(create_app(settings)) as client:
        files = [("files", ("p.png", encode(make_page()), "image/png"))]
        batch = client.post("/api/batches", files=files).json()
        run = client.post(
            "/api/runs", json={"pipeline": hitl_pipeline().model_dump(), "batch_id": batch["id"]}
        ).json()
        for _ in range(200):
            run = client.get(f"/api/runs/{run['id']}").json()
            if run["status"] == "awaiting_input":
                break
        assert run["status"] == "awaiting_input"
        node = run["items"][0]["nodes"]["refine"]
        assert node["interaction"]["kind"] == "mask_editor"
        assert node["interaction"]["params"] == {"label": "foreground", "color": "#f59e0b"}
        for ref in node["interaction"]["payload"].values():
            assert client.get(f"/api/artifacts/{ref['id']}").status_code == 200

        url = f"/api/runs/{run['id']}/items/{run['items'][0]['item_id']}/nodes/refine/input"
        mask = painted_mask((120, 80), (20, 20, 40, 40))
        resp = client.post(url, files={"mask": ("mask.png", io.BytesIO(mask), "image/png")})
        assert resp.status_code == 200 and resp.json()["status"] == "running"
        assert (
            client.post(url, files={"mask": ("m.png", io.BytesIO(mask), "image/png")}).status_code
            == 409
        )

        for _ in range(200):
            run = client.get(f"/api/runs/{run['id']}").json()
            if run["status"] == "completed":
                break
        assert run["status"] == "completed"
        assert (
            client.post(
                f"/api/runs/{run['id']}/items/x/nodes/refine/input", files={"mask": ("m", b"", "x")}
            ).status_code
            == 409
        )
        assert (
            client.post("/api/runs/nope/items/x/nodes/y/input", data={"a": "b"}).status_code == 404
        )
