"""Template AI Segmentation - the reference blueprint for CPU model plugins.

Copy this package to integrate a research model (ONNX Runtime shown here; a PyTorch CPU model
works the same way - load it in ``setup`` and call it in ``process``). The life-cycle is:

    setup()       -> load the model ONCE per server process (lazily, on first use)
    preprocess()  -> PIL image  -> model tensor
    session.run() -> inference on CPU
    postprocess() -> model tensor -> PIL mask (class ids) at the original resolution
"""

from __future__ import annotations

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from docflow.core import BaseProcessor, Port, PortType, ProcessContext

from .model import load_session


class SegmentationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inference_size: int = Field(
        768,
        ge=128,
        le=2048,
        multiple_of=64,
        title="Inference size",
        description="Longest image side fed to the model (px). Lower is faster.",
    )
    confidence: float = Field(
        0.5,
        ge=0.0,
        le=1.0,
        title="Confidence",
        description="Probability above which a pixel is labelled foreground.",
        json_schema_extra={"x-step": 0.05},  # UI hint: slider step
    )
    overlay_opacity: float = Field(
        0.55, ge=0.0, le=1.0, title="Overlay opacity", json_schema_extra={"x-step": 0.05}
    )


OVERLAY_COLOR = np.array([245, 158, 11], dtype=np.float32)  # amber, matches PIXEL_MASK port


class TemplateSegmentation(BaseProcessor[SegmentationConfig]):
    id = "ai_segmentation"
    name = "AI Segmentation (Template)"
    category = "AI Models"
    description = (
        "Reference ONNX Runtime (CPU) plugin: RGB page in, per-pixel foreground mask out. "
        "Swap in your own model.onnx to run a real network."
    )
    version = "0.1.0"
    icon = "brain-circuit"
    inputs = [Port("image", PortType.IMAGE_RGB, label="RGB")]
    outputs = [
        Port("mask", PortType.PIXEL_MASK, label="Mask"),
        Port("overlay", PortType.IMAGE_RGB, label="Overlay", optional=True),
    ]
    config_model = SegmentationConfig

    def setup(self) -> None:
        self.session, self.model_description = load_session()
        self.input_name = self.session.get_inputs()[0].name

    # ------------------------------------------------------------------ pipeline
    @staticmethod
    def preprocess(image: Image.Image, size: int) -> np.ndarray:
        scale = size / max(image.size)
        if scale < 1:
            new = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
            image = image.resize(new, Image.Resampling.BILINEAR)
        arr = np.asarray(image, dtype=np.float32) / 255.0  # H, W, 3
        return arr.transpose(2, 0, 1)[np.newaxis]  # 1, 3, H, W

    @staticmethod
    def postprocess(prob: np.ndarray, size: tuple[int, int], confidence: float) -> Image.Image:
        prob_map = Image.fromarray(prob[0, 0].astype(np.float32))  # mode "F"
        prob_map = prob_map.resize(size, Image.Resampling.BILINEAR)
        labels = (np.asarray(prob_map) > confidence).astype(np.uint8)  # class ids 0 / 1
        return Image.fromarray(labels)

    def process(self, inputs, config: SegmentationConfig, context: ProcessContext):
        image: Image.Image = inputs["image"].convert("RGB")
        tensor = self.preprocess(image, config.inference_size)
        (prob,) = self.session.run(None, {self.input_name: tensor})
        mask = self.postprocess(prob, image.size, config.confidence)
        context.logger.debug("segmented %s with %s", context.item_id, self.model_description)

        rgb = np.asarray(image, dtype=np.float32)
        alpha = (np.asarray(mask, dtype=np.float32) * config.overlay_opacity)[..., None]
        overlay = rgb * (1 - alpha) + OVERLAY_COLOR * alpha
        return {"mask": mask, "overlay": Image.fromarray(overlay.round().astype(np.uint8))}
