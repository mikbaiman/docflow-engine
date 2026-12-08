"""Small, dependency-free image helpers shared by plugins and the preview endpoint."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageOps

STANDARD_MODES = frozenset({"1", "L", "RGB", "RGBA"})


def to_standard_mode(img: Image.Image) -> Image.Image:
    """Return ``img`` in one of the 8-bit modes ``1``, ``L``, ``RGB`` or ``RGBA``.

    High bit-depth grayscale (16-bit / float TIFF scans) is min-max stretched to 8 bits.
    """
    if img.mode in STANDARD_MODES:
        return img
    if img.mode in ("I;16", "I;16B", "I;16L", "I;16N", "I", "F"):
        arr = np.asarray(img, dtype=np.float64)
        lo, hi = float(arr.min()), float(arr.max())
        scaled = (arr - lo) / (hi - lo) * 255.0 if hi > lo else np.zeros_like(arr)
        return Image.fromarray(scaled.round().astype(np.uint8))  # uint8 2-D -> mode "L"
    if img.mode in ("LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        return img.convert("RGBA")
    return img.convert("RGB")


def open_first_frame(path, *, exif: bool = True) -> Image.Image:
    """Open an image file and return its first frame (EXIF-oriented by default), fully loaded."""
    with Image.open(path) as img:
        img.seek(0)
        frame = (ImageOps.exif_transpose(img) if exif else None) or img
        frame.load()
        return frame.copy()
