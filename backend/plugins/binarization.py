"""Configurable Binarization - global threshold or Otsu's method."""

from __future__ import annotations

from typing import Literal

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from docflow.core import BaseProcessor, Port, PortType, ProcessContext
from docflow.core.imaging import to_standard_mode


class BinarizationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: Literal["global", "otsu"] = Field(
        "global",
        title="Method",
        description="Global uses the fixed threshold below; Otsu picks it automatically.",
    )
    threshold: int = Field(
        128,
        ge=0,
        le=255,
        title="Threshold",
        description="Pixels brighter than this become white.",
        # UI hint (optional): only show this control when method == "global".
        json_schema_extra={"x-visible-if": {"method": "global"}},
    )
    invert: bool = Field(False, title="Invert", description="Swap black and white.")


def otsu_threshold(gray: np.ndarray) -> int:
    """Otsu's method: the threshold maximising between-class variance (pure NumPy)."""
    hist = np.bincount(gray.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total == 0:
        return 128
    levels = np.arange(256)
    weight_bg = np.cumsum(hist)
    weight_fg = total - weight_bg
    cum_mean = np.cumsum(hist * levels)
    mean_total = cum_mean[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        mean_bg = cum_mean / weight_bg
        mean_fg = (mean_total - cum_mean) / weight_fg
        between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
    between = np.nan_to_num(between, nan=-1.0)
    return int(np.argmax(between))


class Binarization(BaseProcessor[BinarizationConfig]):
    id = "binarization"
    name = "Binarization"
    category = "Preprocessing"
    description = "Converts an image to pure black & white using a global or Otsu threshold."
    icon = "contrast"
    inputs = [Port("image", PortType.IMAGE, label="Image")]
    outputs = [
        Port("image", PortType.IMAGE_BINARY, label="Binary"),
        Port("stats", PortType.JSON_DATA, label="Stats", optional=True),
    ]
    config_model = BinarizationConfig

    def process(self, inputs, config: BinarizationConfig, context: ProcessContext):
        gray = np.asarray(to_standard_mode(inputs["image"]).convert("L"), dtype=np.uint8)
        threshold = otsu_threshold(gray) if config.method == "otsu" else config.threshold
        binary = gray > threshold
        if config.invert:
            binary = ~binary
        out = Image.fromarray(np.where(binary, 255, 0).astype(np.uint8))
        stats = {
            "method": config.method,
            "threshold": int(threshold),
            "foreground_ratio": round(float((~binary).mean()), 6),
        }
        return {"image": out, "stats": stats}
