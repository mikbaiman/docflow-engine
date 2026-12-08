"""Connected Components / Glyph Extractor.

Labels the connected regions of a segmentation mask, filters them by size and returns one
cropped image + bounding box per glyph (in reading order), plus the same data as JSON.
"""

from __future__ import annotations

from typing import Literal

import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field
from scipy import ndimage

from docflow.core import BaseProcessor, Port, PortType, ProcessContext


class GlyphConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connectivity: Literal[4, 8] = Field(8, title="Connectivity", description="Pixel neighbourhood.")
    min_area: int = Field(12, ge=1, le=100_000, title="Min area (px)", description="Drop specks.")
    max_area: int = Field(
        0, ge=0, le=10_000_000, title="Max area (px)", description="0 = no upper limit."
    )
    padding: int = Field(2, ge=0, le=50, title="Crop padding (px)")
    mask_class: int = Field(
        0, ge=0, le=255, title="Mask class", description="0 = any non-background class."
    )
    max_glyphs: int = Field(5000, ge=1, le=50_000, title="Max glyphs")
    transparent_background: bool = Field(
        False, title="Masked crops", description="Make pixels outside the glyph transparent."
    )


def reading_order(boxes: list[dict]) -> list[dict]:
    """Sort top-to-bottom by text line, then left-to-right (tolerant to slight skew)."""
    if not boxes:
        return boxes
    median_h = float(np.median([b["height"] for b in boxes]))
    tol = max(1.0, median_h * 0.5)
    ordered = sorted(boxes, key=lambda b: b["cy"])
    lines: list[list[dict]] = []
    for box in ordered:
        if lines and abs(box["cy"] - np.mean([b["cy"] for b in lines[-1]])) <= tol:
            lines[-1].append(box)
        else:
            lines.append([box])
    return [b for line in lines for b in sorted(line, key=lambda b: b["x"])]


class GlyphExtractor(BaseProcessor[GlyphConfig]):
    id = "glyph_extractor"
    name = "Glyph Extractor"
    category = "Structure"
    description = (
        "Finds connected components in a mask and crops each glyph from the page, with its "
        "bounding box (x, y, width, height) and area."
    )
    icon = "scan-text"
    inputs = [
        Port("mask", PortType.PIXEL_MASK, label="Mask"),
        Port("image", PortType.IMAGE_RGB, label="RGB"),
    ]
    outputs = [
        Port("glyphs", PortType.GLYPH_COLLECTION, label="Glyphs"),
        Port("data", PortType.JSON_DATA, label="Boxes"),
    ]
    config_model = GlyphConfig

    def process(self, inputs, config: GlyphConfig, context: ProcessContext):
        image: Image.Image = inputs["image"].convert("RGB")
        labels_in = np.asarray(inputs["mask"].convert("L"))
        if labels_in.shape != (image.height, image.width):
            raise ValueError(f"mask {labels_in.shape[::-1]} and image {image.size} differ in size")
        binary = labels_in == config.mask_class if config.mask_class else labels_in > 0

        structure = ndimage.generate_binary_structure(2, 2 if config.connectivity == 8 else 1)
        labels, count = ndimage.label(binary, structure=structure)
        areas = ndimage.sum_labels(binary, labels, index=np.arange(1, count + 1))
        slices = ndimage.find_objects(labels)

        boxes = []
        for idx, (sl, area) in enumerate(zip(slices, areas, strict=True), start=1):
            if sl is None or area < config.min_area:
                continue
            if config.max_area and area > config.max_area:
                continue
            y0, x0 = sl[0].start, sl[1].start
            h, w = sl[0].stop - y0, sl[1].stop - x0
            boxes.append(
                {
                    "label_id": idx,
                    "x": int(x0),
                    "y": int(y0),
                    "width": int(w),
                    "height": int(h),
                    "area": int(area),
                    "cx": round(x0 + w / 2, 2),
                    "cy": round(y0 + h / 2, 2),
                }
            )
        boxes = reading_order(boxes)[: config.max_glyphs]

        glyphs = []
        pad = config.padding
        for gid, box in enumerate(boxes):
            x0 = max(0, box["x"] - pad)
            y0 = max(0, box["y"] - pad)
            x1 = min(image.width, box["x"] + box["width"] + pad)
            y1 = min(image.height, box["y"] + box["height"] + pad)
            crop = image.crop((x0, y0, x1, y1))
            if config.transparent_background:
                alpha = (labels[y0:y1, x0:x1] == box["label_id"]).astype(np.uint8) * 255
                crop = crop.convert("RGBA")
                crop.putalpha(Image.fromarray(alpha))
            meta = {k: v for k, v in box.items() if k != "label_id"}
            box_out = {"id": gid, **meta}
            box.clear()
            box.update(box_out)
            glyphs.append({**box_out, "image": crop})

        data = {
            "source": context.source.filename if context.source else None,
            "image_size": [image.width, image.height],
            "count": len(boxes),
            "glyphs": boxes,
        }
        return {"glyphs": glyphs, "data": data}
