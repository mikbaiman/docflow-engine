import pytest

from docflow.core.graph import PipelineValidationError, compile_pipeline, topological_order
from docflow.schemas.pipeline import EdgeSpec, NodeSpec, PipelineSpec

from .conftest import linear_pipeline


def edge(s, t, sp="image", tp="image"):
    return EdgeSpec(source=s, source_port=sp, target=t, target_port=tp)


def messages(spec, registry):
    with pytest.raises(PipelineValidationError) as exc:
        compile_pipeline(spec, registry)
    return " | ".join(i.message for i in exc.value.issues)


def test_topological_order_is_stable():
    edges = [edge("a", "c"), edge("b", "c"), edge("c", "d")]
    assert topological_order(["d", "c", "b", "a"], edges) == ["b", "a", "c", "d"]


def test_cycle_detected():
    assert topological_order(["a", "b"], [edge("a", "b"), edge("b", "a")]) is None


def test_valid_pipeline_compiles(registry):
    compiled = compile_pipeline(linear_pipeline(), registry)
    assert compiled.order == ["load", "rgb", "bin"]
    assert compiled.incoming["bin"] == {"image": ("rgb", "image")}
    assert compiled.configs["bin"].threshold == 128


def test_type_mismatch_rejected(registry):
    # IMAGE (generic) cannot feed the segmentation model which requires IMAGE_RGB.
    spec = PipelineSpec(
        nodes=[
            NodeSpec(id="load", plugin="image_loader"),
            NodeSpec(id="seg", plugin="ai_segmentation"),
        ],
        edges=[edge("load", "seg")],
    )
    assert "Type mismatch" in messages(spec, registry)


def test_mask_cannot_feed_image_input(registry):
    spec = PipelineSpec(
        nodes=[
            NodeSpec(id="load", plugin="image_loader"),
            NodeSpec(id="rgb", plugin="rgb_png_converter"),
            NodeSpec(id="seg", plugin="ai_segmentation"),
            NodeSpec(id="bin", plugin="binarization"),
        ],
        edges=[edge("load", "rgb"), edge("rgb", "seg"), edge("seg", "bin", sp="mask")],
    )
    assert "PIXEL_MASK" in messages(spec, registry)


def test_missing_required_input(registry):
    spec = PipelineSpec(nodes=[NodeSpec(id="bin", plugin="binarization")])
    assert "required input" in messages(spec, registry)


def test_invalid_config_reported_with_field(registry):
    spec = linear_pipeline(threshold=999)
    with pytest.raises(PipelineValidationError) as exc:
        compile_pipeline(spec, registry)
    (issue,) = exc.value.issues
    assert (issue.node_id, issue.field) == ("bin", "threshold")


def test_unknown_plugin_and_port(registry):
    spec = PipelineSpec(
        nodes=[
            NodeSpec(id="x", plugin="nope"),
            NodeSpec(id="load", plugin="image_loader"),
            NodeSpec(id="bin", plugin="binarization"),
        ],
        edges=[edge("load", "bin", sp="missing")],
    )
    msg = messages(spec, registry)
    assert "Unknown plugin" in msg and "no output 'missing'" in msg


def test_double_connection_to_input(registry):
    spec = linear_pipeline()
    spec.edges.append(edge("load", "bin"))
    assert "more than one connection" in messages(spec, registry)


def test_cycle_rejected(registry):
    spec = PipelineSpec(
        nodes=[NodeSpec(id="a", plugin="binarization"), NodeSpec(id="b", plugin="binarization")],
        edges=[edge("a", "b"), edge("b", "a")],
    )
    assert "cycle" in messages(spec, registry)
