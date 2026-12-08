"""Model loading for the template segmentation plugin.

Resolution order for the ONNX model:

1. ``$DOCFLOW_SEGMENTATION_MODEL`` (path to an ``.onnx`` file)
2. ``model.onnx`` next to this file
3. a tiny, procedurally built *demo* network (no download, no weights file)

Any replacement model must follow the same I/O contract:

    input  "image" : float32 [1, 3, H, W], RGB scaled to 0..1
    output "prob"  : float32 [1, 1, H, W], foreground probability 0..1

(For multi-class models output [1, C, H, W] and take ``argmax`` over C in ``postprocess``.)
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def build_demo_model() -> bytes:
    """A 4-op CNN that scores 'ink-ness': darkness -> 3x3 smoothing -> steep sigmoid.

    It stands in for a trained network (e.g. Fast Pixelwise Analysis) so the plugin is fully
    runnable on CPU without shipping weights.
    """
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    luminance = np.array([0.299, 0.587, 0.114], dtype=np.float32).reshape(1, 3, 1, 1)
    blur = np.full((1, 1, 3, 3), 1.0 / 9.0, dtype=np.float32)
    initializers = [
        numpy_helper.from_array(-luminance, "w_dark"),  # -luminance
        numpy_helper.from_array(np.array([1.0], np.float32), "b_dark"),  # 1 - luminance
        numpy_helper.from_array(blur, "w_blur"),
        numpy_helper.from_array(np.array([0.5], np.float32), "center"),
        numpy_helper.from_array(np.array([14.0], np.float32), "gain"),
    ]
    nodes = [
        helper.make_node("Conv", ["image", "w_dark", "b_dark"], ["darkness"]),
        helper.make_node("Conv", ["darkness", "w_blur"], ["smooth"], pads=[1, 1, 1, 1]),
        helper.make_node("Sub", ["smooth", "center"], ["centered"]),
        helper.make_node("Mul", ["centered", "gain"], ["logits"]),
        helper.make_node("Sigmoid", ["logits"], ["prob"]),
    ]
    graph = helper.make_graph(
        nodes,
        "docflow_demo_ink_segmenter",
        [helper.make_tensor_value_info("image", TensorProto.FLOAT, [1, 3, "H", "W"])],
        [helper.make_tensor_value_info("prob", TensorProto.FLOAT, [1, 1, "H", "W"])],
        initializers,
    )
    model = helper.make_model(
        graph, producer_name="docflow", opset_imports=[helper.make_opsetid("", 17)]
    )
    model.ir_version = 8  # widely supported by onnxruntime releases
    onnx.checker.check_model(model)
    return model.SerializeToString()


def resolve_model() -> tuple[bytes | str, str]:
    """Return (model bytes or path, human readable description)."""
    env = os.environ.get("DOCFLOW_SEGMENTATION_MODEL")
    if env:
        return env, f"custom model ({env})"
    local = HERE / "model.onnx"
    if local.is_file():
        return str(local), f"bundled model ({local.name})"
    return build_demo_model(), "procedural demo model"


def load_session(threads: int = 0):
    """Create a CPU-only ONNX Runtime session."""
    import onnxruntime as ort

    source, description = resolve_model()
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    session = ort.InferenceSession(source, options, providers=["CPUExecutionProvider"])
    return session, description
