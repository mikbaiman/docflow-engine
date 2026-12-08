import numpy as np
from PIL import Image

from docflow.core.executor import PipelineExecutor
from docflow.core.graph import compile_pipeline
from docflow.core.runs import RunManager
from docflow.schemas.pipeline import EdgeSpec, NodeSpec, PipelineSpec
from docflow.schemas.run import NodeStatus, RunStatus

from .conftest import linear_pipeline


def run_all(registry, store, batches, batch, spec):
    executor = PipelineExecutor(registry, store)
    compiled = compile_pipeline(spec, registry)
    return [executor.run_item(compiled, item, run_id="r1") for item in batches.source_items(batch)]


def test_linear_pipeline_produces_binary_images(registry, store, batches, batch):
    results = run_all(registry, store, batches, batch, linear_pipeline())
    assert len(results) == 3
    assert {s.status for s in results[0].values()} == {NodeStatus.DONE}
    for states in results:
        # identical pixels across items (PNG vs grayscale TIFF) are deduplicated via the cache
        assert {s.status for s in states.values()} <= {NodeStatus.DONE, NodeStatus.CACHED}
        out = store.get_value(states["bin"].outputs["image"].id)
        assert out.mode == "L"
        assert set(np.unique(np.asarray(out))) <= {0, 255}
        assert store.get_value(states["rgb"].outputs["image"].id).mode == "RGB"
        assert store.get_value(states["bin"].outputs["stats"].id)["threshold"] == 128


def test_second_run_is_fully_cached(registry, store, batches, batch):
    run_all(registry, store, batches, batch, linear_pipeline())
    again = run_all(registry, store, batches, batch, linear_pipeline())
    assert all(s.status == NodeStatus.CACHED for states in again for s in states.values())


def test_config_change_only_recomputes_downstream(registry, store, batches, batch):
    first = run_all(registry, store, batches, batch, linear_pipeline(threshold=128))
    second = run_all(registry, store, batches, batch, linear_pipeline(threshold=10))
    assert second[0]["bin"].status == NodeStatus.DONE
    for a, b in zip(first, second, strict=True):
        assert b["load"].status == b["rgb"].status == NodeStatus.CACHED
        assert a["bin"].outputs["image"].id != b["bin"].outputs["image"].id


def test_failure_skips_downstream(registry, store, batches, batch, monkeypatch):
    proc = registry.get("rgb_png_converter")

    def boom(*_args, **_kwargs):
        raise RuntimeError("kaput")

    monkeypatch.setattr(proc, "process", boom)
    monkeypatch.setattr(proc, "cacheable", False)
    (states, *_) = run_all(registry, store, batches, batch, linear_pipeline())
    assert states["load"].status == NodeStatus.DONE
    assert states["rgb"].status == NodeStatus.FAILED and "kaput" in states["rgb"].error
    assert states["bin"].status == NodeStatus.SKIPPED


def test_branching_pipeline_with_segmentation(registry, store, batches, batch):
    spec = linear_pipeline()
    spec.nodes.append(NodeSpec(id="seg", plugin="ai_segmentation", config={"inference_size": 128}))
    spec.edges.append(
        EdgeSpec(source="rgb", source_port="image", target="seg", target_port="image")
    )
    (states, *_) = run_all(registry, store, batches, batch, spec)
    mask = store.get_value(states["seg"].outputs["mask"].id)
    assert mask.size == (120, 80)
    labels = np.asarray(mask)
    assert set(np.unique(labels)) == {0, 1}
    # the dark "text" block is foreground, the paper is background
    assert labels[35, 60] == 1 and labels[5, 5] == 0
    assert isinstance(store.get_value(states["seg"].outputs["overlay"].id), Image.Image)


def test_run_manager_tracks_progress(registry, store, batches, batch):
    manager = RunManager(registry, store, batches, max_workers=1)
    try:
        view = manager.submit(linear_pipeline(), batch.id)
        assert view.status in (RunStatus.QUEUED, RunStatus.RUNNING)
        final = manager.wait(view.id, timeout=30)
        assert final.status == RunStatus.COMPLETED
        assert final.node_summary["bin"].done == 3
        assert store.load_document("runs", view.id) is not None
    finally:
        manager.shutdown()


def test_empty_pipeline_rejected(registry, store, batches, batch):
    import pytest

    from docflow.core.graph import PipelineValidationError

    with pytest.raises(PipelineValidationError):
        RunManager(registry, store, batches).submit(PipelineSpec(), batch.id)
