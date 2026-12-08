"""Batch Export & Bundle Packager - sink node producing one downloadable .zip per document.

Connect any of the optional inputs; the bundle contains every connected artifact plus a
``manifest.json``. Download a single bundle from the artifact viewer, or every document's
bundle at once with *Download all* in the inspector (``GET /api/runs/{run}/nodes/{node}/download``).
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import UTC, datetime
from pathlib import PurePath

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from docflow.core import BaseProcessor, Port, PortType, ProcessContext
from docflow.core.codecs import colorize_mask

_FIXED_TIME = (1980, 1, 1, 0, 0, 0)


class BundleConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_mask_preview: bool = Field(
        True, title="Coloured mask preview", description="Add mask_preview.png next to mask.png."
    )
    include_glyph_crops: bool = Field(True, title="Glyph crops", description="One PNG per glyph.")
    include_timestamp: bool = Field(
        False,
        title="Timestamp in manifest",
        description="Off keeps bundles byte-identical across runs (better caching).",
    )


def _png(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


class BundleExporter(BaseProcessor[BundleConfig]):
    id = "bundle_exporter"
    name = "Bundle Exporter"
    category = "Export"
    description = (
        "Packages images, masks, glyphs and structured JSON/XML of each document into a .zip."
    )
    icon = "package"
    inputs = [
        Port("image", PortType.IMAGE, label="Image", optional=True),
        Port("image_2", PortType.IMAGE, label="Image 2", optional=True),
        Port("mask", PortType.PIXEL_MASK, label="Mask", optional=True),
        Port("glyphs", PortType.GLYPH_COLLECTION, label="Glyphs", optional=True),
        Port("data", PortType.JSON_DATA, label="JSON", optional=True),
        Port("xml", PortType.XML_DOCUMENT, label="XML", optional=True),
    ]
    outputs = [Port("bundle", PortType.ARCHIVE_ZIP, label="Bundle")]
    config_model = BundleConfig

    def process(self, inputs, config: BundleConfig, context: ProcessContext):
        if not inputs:
            raise ValueError("connect at least one input to the Bundle Exporter")
        stem = (
            re.sub(r"[^\w.-]+", "_", PurePath(context.source.filename).stem)
            if context.source
            else "document"
        )
        files: dict[str, bytes] = {}

        for port in ("image", "image_2"):
            if port in inputs:
                files[f"{port}.png"] = _png(inputs[port])
        if "mask" in inputs:
            files["mask.png"] = _png(inputs["mask"])
            if config.include_mask_preview:
                files["mask_preview.png"] = _png(colorize_mask(inputs["mask"]))
        if "glyphs" in inputs:
            glyphs = inputs["glyphs"]
            files["glyphs/index.json"] = json.dumps(
                [{k: v for k, v in g.items() if k != "image"} for g in glyphs], indent=2
            ).encode()
            if config.include_glyph_crops:
                for g in glyphs:
                    files[f"glyphs/glyph_{int(g['id']):05d}.png"] = _png(g["image"])
        if "data" in inputs:
            files["data.json"] = json.dumps(inputs["data"], indent=2, ensure_ascii=False).encode()
        if "xml" in inputs:
            files["document.xml"] = inputs["xml"].encode("utf-8")

        manifest = {
            "document": stem,
            "source_file": context.source.filename if context.source else None,
            "files": sorted(files),
            "generator": "docflow-engine bundle_exporter",
        }
        if config.include_timestamp:
            manifest["created_at"] = datetime.now(UTC).isoformat()
        files["manifest.json"] = json.dumps(manifest, indent=2).encode()

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for name in sorted(files):
                zf.writestr(zipfile.ZipInfo(f"{stem}/{name}", date_time=_FIXED_TIME), files[name])
        return {"bundle": buf.getvalue()}
