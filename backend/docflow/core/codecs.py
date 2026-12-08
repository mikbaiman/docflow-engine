"""Value codecs (bytes <-> Python values) and preview renderers for the built-in port types."""

from __future__ import annotations

import io
import json
import math
import zipfile
from typing import Any

from PIL import Image, ImageDraw


class PngImageCodec:
    """Lossless PNG codec for :class:`PIL.Image.Image` values."""

    media_type = "image/png"
    extension = "png"

    def encode(self, value: Any) -> bytes:
        if not isinstance(value, Image.Image):
            raise TypeError(f"expected PIL.Image.Image, got {type(value).__name__}")
        buf = io.BytesIO()
        value.save(buf, format="PNG", optimize=False)
        return buf.getvalue()

    def decode(self, data: bytes) -> Any:
        image = Image.open(io.BytesIO(data))
        image.load()
        return image


class JsonCodec:
    """Canonical JSON codec for plain Python data."""

    media_type = "application/json"
    extension = "json"

    def encode(self, value: Any) -> bytes:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

    def decode(self, data: bytes) -> Any:
        return json.loads(data)


class TextCodec:
    """UTF-8 text (e.g. XML documents)."""

    def __init__(self, media_type: str, extension: str) -> None:
        self.media_type = media_type
        self.extension = extension

    def encode(self, value: Any) -> bytes:
        if not isinstance(value, str):
            raise TypeError(f"expected str, got {type(value).__name__}")
        return value.encode("utf-8")

    def decode(self, data: bytes) -> Any:
        return data.decode("utf-8")


class BytesCodec:
    """Opaque binary payloads (e.g. zip archives)."""

    def __init__(self, media_type: str, extension: str) -> None:
        self.media_type = media_type
        self.extension = extension

    def encode(self, value: Any) -> bytes:
        if not isinstance(value, bytes | bytearray):
            raise TypeError(f"expected bytes, got {type(value).__name__}")
        return bytes(value)

    def decode(self, data: bytes) -> Any:
        return data


class GlyphCollectionCodec:
    """A list of glyph dicts ``{"id", "x", "y", "width", "height", ..., "image": PIL.Image}``.

    Stored as a zip: ``index.json`` (metadata, without pixels) + ``glyph_00000.png`` crops.
    """

    media_type = "application/zip"
    extension = "zip"

    def encode(self, value: Any) -> bytes:
        if not isinstance(value, list):
            raise TypeError(f"expected a list of glyphs, got {type(value).__name__}")
        buf = io.BytesIO()
        index = []
        # Fixed timestamps keep the archive bytes deterministic (content-addressed caching).
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for glyph in value:
                meta = {k: v for k, v in glyph.items() if k != "image"}
                name = f"glyph_{int(glyph['id']):05d}.png"
                meta["file"] = name
                index.append(meta)
                img_buf = io.BytesIO()
                glyph["image"].save(img_buf, format="PNG")
                zf.writestr(
                    zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)), img_buf.getvalue()
                )
            zf.writestr(
                zipfile.ZipInfo("index.json", date_time=(1980, 1, 1, 0, 0, 0)),
                json.dumps(index, sort_keys=True),
            )
        return buf.getvalue()

    def decode(self, data: bytes) -> Any:
        glyphs = []
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for meta in json.loads(zf.read("index.json")):
                image = Image.open(io.BytesIO(zf.read(meta["file"])))
                image.load()
                glyphs.append({**{k: v for k, v in meta.items() if k != "file"}, "image": image})
        return glyphs


# --------------------------------------------------------------------------- previews
# Distinct colours for mask class ids 0..N (0 = background, rendered white).
MASK_PALETTE = [
    (255, 255, 255),
    (245, 158, 11),
    (59, 130, 246),
    (16, 185, 129),
    (239, 68, 68),
    (168, 85, 247),
    (236, 72, 153),
    (20, 184, 166),
    (234, 179, 8),
    (99, 102, 241),
]


def colorize_mask(mask: Image.Image) -> Image.Image:
    """Render a class-id mask with a categorical palette."""
    flat = [c for rgb in MASK_PALETTE for c in rgb]
    flat += [128] * (768 - len(flat))
    paletted = mask.convert("L").convert("P")
    paletted.putpalette(flat)
    return paletted.convert("RGB")


def glyph_contact_sheet(glyphs: list[dict], cell: int = 48, max_items: int = 400) -> Image.Image:
    """Grid of glyph crops (letter-boxed into square cells) for previews."""
    shown = glyphs[:max_items]
    cols = max(1, min(20, math.ceil(math.sqrt(len(shown) or 1) * 1.6)))
    rows = max(1, math.ceil(len(shown) / cols))
    pad = 4
    sheet = Image.new("RGB", (cols * (cell + pad) + pad, rows * (cell + pad) + pad), "white")
    draw = ImageDraw.Draw(sheet)
    for i, glyph in enumerate(shown):
        x = pad + (i % cols) * (cell + pad)
        y = pad + (i // cols) * (cell + pad)
        draw.rectangle([x - 1, y - 1, x + cell, y + cell], outline=(228, 228, 231))
        crop = glyph["image"].convert("RGB")
        crop.thumbnail((cell, cell))
        sheet.paste(crop, (x + (cell - crop.width) // 2, y + (cell - crop.height) // 2))
    return sheet
