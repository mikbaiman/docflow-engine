"""Typed ports.

A *port type* is a string identifier plus metadata (label, colour, parent type and a codec
that knows how to persist values of that type). Types form a small hierarchy: an output of
type ``IMAGE_RGB`` may be wired into an input that accepts the more general ``IMAGE``.

Built-in types are registered below. Plugins may register additional types by calling
:func:`register_port_type` at import time - nothing else in the engine, API or UI needs to
change, because the UI receives the full type table from ``GET /api/plugins``.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from PIL import Image

from docflow.core.codecs import (
    MASK_PALETTE,
    BytesCodec,
    GlyphCollectionCodec,
    JsonCodec,
    PngImageCodec,
    TextCodec,
    colorize_mask,
    glyph_contact_sheet,
)

__all__ = ["MASK_PALETTE", "Codec", "PortType", "PortTypeInfo", "colorize_mask"]


class Codec(Protocol):
    """Serialises port values to bytes (for the artifact store) and back."""

    media_type: str
    extension: str

    def encode(self, value: Any) -> bytes: ...

    def decode(self, data: bytes) -> Any: ...


@dataclass(frozen=True)
class PortTypeInfo:
    id: str
    label: str
    color: str
    description: str = ""
    parent: str | None = None
    codec: Codec = field(default_factory=PngImageCodec, compare=False, repr=False)
    # Optional: turn a decoded value into a human-friendly preview image (e.g. colour a mask).
    preview: Callable[[Any], Image.Image] | None = field(default=None, compare=False, repr=False)

    @property
    def previewable(self) -> bool:
        """True if the artifact viewer can render values of this type as an image."""
        return self.preview is not None or self.codec.media_type.startswith("image/")


class PortType:
    """Identifiers of the built-in port types (plain strings, so plugins can add their own)."""

    IMAGE = "IMAGE"
    IMAGE_RGB = "IMAGE_RGB"
    IMAGE_GRAYSCALE = "IMAGE_GRAYSCALE"
    IMAGE_BINARY = "IMAGE_BINARY"
    PIXEL_MASK = "PIXEL_MASK"
    JSON_DATA = "JSON_DATA"
    GLYPH_COLLECTION = "GLYPH_COLLECTION"
    XML_DOCUMENT = "XML_DOCUMENT"
    ARCHIVE_ZIP = "ARCHIVE_ZIP"


_lock = threading.Lock()
_PORT_TYPES: dict[str, PortTypeInfo] = {}


def register_port_type(info: PortTypeInfo, *, replace: bool = False) -> PortTypeInfo:
    """Register a port type. Re-registering an identical id is a no-op unless ``replace``."""
    with _lock:
        if info.parent is not None and info.parent not in _PORT_TYPES:
            raise ValueError(f"unknown parent port type {info.parent!r} for {info.id!r}")
        if info.id in _PORT_TYPES and not replace:
            return _PORT_TYPES[info.id]
        _PORT_TYPES[info.id] = info
        return info


def get_port_type(type_id: str) -> PortTypeInfo:
    try:
        return _PORT_TYPES[type_id]
    except KeyError:
        raise KeyError(f"unknown port type {type_id!r}") from None


def all_port_types() -> list[PortTypeInfo]:
    return list(_PORT_TYPES.values())


def is_compatible(output_type: str, input_type: str) -> bool:
    """True if a value of ``output_type`` may flow into an input declared as ``input_type``."""
    current: str | None = output_type
    while current is not None:
        if current == input_type:
            return True
        info = _PORT_TYPES.get(current)
        current = info.parent if info else None
    return False


_png = PngImageCodec()
for _info in (
    PortTypeInfo(
        PortType.IMAGE, "Image", "#64748b", "Any raster image (mode preserved).", codec=_png
    ),
    PortTypeInfo(
        PortType.IMAGE_RGB, "RGB Image", "#3b82f6", "3-channel 8-bit RGB.", PortType.IMAGE, _png
    ),
    PortTypeInfo(
        PortType.IMAGE_GRAYSCALE,
        "Grayscale",
        "#a855f7",
        "Single-channel 8-bit image.",
        PortType.IMAGE,
        _png,
    ),
    PortTypeInfo(
        PortType.IMAGE_BINARY,
        "Binary Image",
        "#18181b",
        "Black & white image (0 / 255).",
        PortType.IMAGE_GRAYSCALE,
        _png,
    ),
    PortTypeInfo(
        PortType.PIXEL_MASK,
        "Pixel Mask",
        "#f59e0b",
        "Per-pixel class labels (uint8, single channel).",
        None,
        _png,
        colorize_mask,
    ),
    PortTypeInfo(PortType.JSON_DATA, "JSON", "#10b981", "Structured data.", None, JsonCodec()),
    PortTypeInfo(
        PortType.GLYPH_COLLECTION,
        "Glyphs",
        "#ec4899",
        "Cropped glyph images with bounding boxes (zip of PNGs + index.json).",
        None,
        GlyphCollectionCodec(),
        glyph_contact_sheet,
    ),
    PortTypeInfo(
        PortType.XML_DOCUMENT,
        "XML",
        "#0d9488",
        "Structured XML document.",
        None,
        TextCodec("application/xml", "xml"),
    ),
    PortTypeInfo(
        PortType.ARCHIVE_ZIP,
        "Zip bundle",
        "#78716c",
        "Downloadable .zip archive.",
        None,
        BytesCodec("application/zip", "zip"),
    ),
):
    register_port_type(_info)
