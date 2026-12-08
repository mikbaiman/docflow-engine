"""Typed ports.

A *port type* is a string identifier plus metadata (label, colour, parent type and a codec
that knows how to persist values of that type). Types form a small hierarchy: an output of
type ``IMAGE_RGB`` may be wired into an input that accepts the more general ``IMAGE``.

Built-in types are registered below. Plugins may register additional types by calling
:func:`register_port_type` at import time - nothing else in the engine, API or UI needs to
change, because the UI receives the full type table from ``GET /api/plugins``.
"""

from __future__ import annotations

import io
import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from PIL import Image


class Codec(Protocol):
    """Serialises port values to bytes (for the artifact store) and back."""

    media_type: str
    extension: str

    def encode(self, value: Any) -> bytes: ...

    def decode(self, data: bytes) -> Any: ...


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
        return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()

    def decode(self, data: bytes) -> Any:
        return json.loads(data)


@dataclass(frozen=True)
class PortTypeInfo:
    id: str
    label: str
    color: str
    description: str = ""
    parent: str | None = None
    codec: Codec = field(default_factory=PngImageCodec, compare=False, repr=False)
    # Optional: turn a decoded value into a human-friendly preview image (e.g. colour a mask).
    preview: Callable[[Image.Image], Image.Image] | None = field(
        default=None, compare=False, repr=False
    )


class PortType:
    """Identifiers of the built-in port types (plain strings, so plugins can add their own)."""

    IMAGE = "IMAGE"
    IMAGE_RGB = "IMAGE_RGB"
    IMAGE_GRAYSCALE = "IMAGE_GRAYSCALE"
    IMAGE_BINARY = "IMAGE_BINARY"
    PIXEL_MASK = "PIXEL_MASK"
    JSON_DATA = "JSON_DATA"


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
    paletted = mask.convert("L").copy()
    paletted = paletted.convert("P")
    paletted.putpalette(flat)
    return paletted.convert("RGB")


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
):
    register_port_type(_info)
