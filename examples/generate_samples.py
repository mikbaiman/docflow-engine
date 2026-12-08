"""Generate deterministic synthetic document images for trying out docflow pipelines.

    uv run --directory backend python ../examples/generate_samples.py [OUTPUT_DIR]

Only Pillow + NumPy are needed. The backend imports :func:`generate` to auto-seed the samples
on start-up, so keep this module free of side effects at import time.

Images produced:

* ``score_page_01.png``              - music score: 5-line staves, clefs, noteheads, parchment tint
* ``manuscript_uneven_lighting.png`` - aged page with a strong illumination gradient: any single
                                        global threshold (fixed or Otsu) fails somewhere on it
* ``clean_typed_document.jpg``       - high-contrast typed page saved as JPEG (format conversion)
* ``chant_fragment.tif``             - grayscale TIFF of square-note chant (TIFF + 1-channel input)
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DEFAULT_OUTPUT = Path(__file__).resolve().parent / "sample_images"
SEED = 1234

_LOREM_TEXT = (
    "Kyrie eleison Christe eleison Gloria in excelsis Deo et in terra pax hominibus bonae "
    "voluntatis laudamus te benedicimus te adoramus te glorificamus te gratias agimus tibi "
    "propter magnam gloriam tuam Domine Deus Rex caelestis Deus Pater omnipotens"
)
LOREM = _LOREM_TEXT.split()


# --------------------------------------------------------------------------- helpers
def _font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        return ImageFont.load_default(size=size)
    except (TypeError, OSError):  # very old Pillow / no FreeType
        return ImageFont.load_default()


def _paper(width: int, height: int, tint: tuple[int, int, int], noise: float, rng) -> np.ndarray:
    base = np.empty((height, width, 3), dtype=np.float32)
    base[:] = tint
    # low-frequency blotches (aged paper) + fine grain
    blotch = rng.normal(0, 1, (height // 40 + 1, width // 40 + 1)).astype(np.float32)
    blotch_img = Image.fromarray(blotch).resize((width, height), Image.Resampling.BICUBIC)
    base += np.asarray(blotch_img)[..., None] * noise * 1.5
    base += rng.normal(0, noise, (height, width, 1)).astype(np.float32)
    return base


def _ink(canvas: np.ndarray, mask: Image.Image, color: tuple[int, int, int], strength=0.92):
    """Composite an 'L' mask (255 = ink) onto a float RGB canvas."""
    alpha = np.asarray(mask, dtype=np.float32)[..., None] / 255.0 * strength
    canvas[:] = canvas * (1 - alpha) + np.asarray(color, dtype=np.float32) * alpha


def _to_image(canvas: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(canvas, 0, 255).round().astype(np.uint8))


def _text_lines(draw: ImageDraw.ImageDraw, rng, box, font, line_gap: int, words_per_line=(6, 10)):
    x0, y0, x1, y1 = box
    y = y0
    while y < y1:
        words = rng.choice(LOREM, size=int(rng.integers(*words_per_line))).tolist()
        line = " ".join(words)
        while line and draw.textlength(line, font=font) > x1 - x0:
            line = line.rsplit(" ", 1)[0]
        draw.text((x0, y), line, fill=255, font=font)
        y += line_gap


# --------------------------------------------------------------------------- images
def score_page(rng) -> Image.Image:
    w, h = 1000, 1300
    canvas = _paper(w, h, (236, 226, 200), 5.0, rng)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.text((w // 2 - 150, 50), "Antiphona · Score page 1", fill=255, font=_font(34))

    gap = 14  # distance between staff lines
    for system in range(9):
        top = 140 + system * 128
        left, right = 70, w - 60
        for line in range(5):
            y = top + line * gap
            d.line([(left, y), (right, y)], fill=255, width=2)
        d.line([(left, top), (left, top + 4 * gap)], fill=255, width=3)
        d.line([(right, top), (right, top + 4 * gap)], fill=255, width=3)
        # stylised G clef: a spiral + vertical stroke
        d.arc([left + 8, top + gap, left + 34, top + 4 * gap], 0, 330, fill=255, width=3)
        d.line([(left + 24, top - 10), (left + 20, top + 4 * gap + 12)], fill=255, width=3)
        x = left + 70
        while x < right - 40:
            step = int(rng.integers(-4, 9))
            cy = top + 4 * gap - step * gap / 2
            filled = rng.random() > 0.25
            box = [x - 9, cy - 6, x + 9, cy + 6]
            if filled:
                d.ellipse(box, fill=255)
            else:
                d.ellipse(box, outline=255, width=3)
            stem_up = step < 4
            sx = x + 8 if stem_up else x - 8
            d.line([(sx, cy), (sx, cy - 42 if stem_up else cy + 42)], fill=255, width=2)
            for k in range(1, (-step) // 2 + 1):  # ledger lines for notes below the staff
                ly = top + 4 * gap + k * gap
                d.line([(x - 14, ly), (x + 14, ly)], fill=255, width=2)
            if rng.random() > 0.85:
                d.line([(x + 30, top), (x + 30, top + 4 * gap)], fill=255, width=2)  # barline
                x += 20
            x += int(rng.integers(38, 62))
    mask = mask.filter(ImageFilter.GaussianBlur(0.6))
    _ink(canvas, mask, (35, 28, 22))
    return _to_image(canvas)


def manuscript_uneven(rng) -> Image.Image:
    w, h = 1000, 1300
    canvas = _paper(w, h, (214, 196, 158), 7.0, rng)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.text((90, 70), "Liber Usualis · fol. 42r", fill=255, font=_font(40))
    _text_lines(d, rng, (90, 150, w - 90, h - 110), _font(30), 46)
    mask = mask.filter(ImageFilter.GaussianBlur(0.8))
    _ink(canvas, mask, (62, 40, 25), strength=0.85)

    # illumination: dark bottom-right corner + vignette (a fixed global threshold fails here)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    diag = (xx / w + yy / h) / 2
    light = 1.08 - 0.62 * diag**1.8
    vignette = 1 - 0.25 * (((xx - w / 2) / w) ** 2 + ((yy - h / 2) / h) ** 2)
    canvas *= (light * vignette)[..., None]
    return _to_image(canvas)


def clean_typed(rng) -> Image.Image:
    w, h = 1000, 1300
    canvas = _paper(w, h, (250, 250, 248), 1.5, rng)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.text((90, 80), "TYPED TRANSCRIPTION", fill=255, font=_font(44))
    d.line([(90, 140), (w - 90, 140)], fill=255, width=3)
    _text_lines(d, rng, (90, 170, w - 90, h - 120), _font(26), 40, (7, 12))
    _ink(canvas, mask, (15, 15, 18), strength=1.0)
    return _to_image(canvas)


def chant_fragment(rng) -> Image.Image:
    w, h = 900, 500
    canvas = _paper(w, h, (225, 225, 225), 4.0, rng)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    gap = 22
    for system in range(2):
        top = 70 + system * 210
        for line in range(4):  # chant uses a 4-line staff
            d.line([(40, top + line * gap), (w - 40, top + line * gap)], fill=255, width=2)
        x = 80
        while x < w - 80:
            y = top + int(rng.integers(-1, 7)) * gap / 2
            d.rectangle([x - 9, y - 9, x + 9, y + 9], fill=255)  # square neume
            if rng.random() > 0.6:
                d.line([(x + 9, y), (x + 9, y + 40)], fill=255, width=2)
            x += int(rng.integers(34, 60))
        _text_lines(d, rng, (60, top + 4 * gap + 20, w - 60, top + 4 * gap + 60), _font(26), 50)
    _ink(canvas, mask.filter(ImageFilter.GaussianBlur(0.5)), (30, 30, 30))
    return _to_image(canvas).convert("L")


SAMPLES: dict[str, tuple[Callable, dict]] = {
    "score_page_01.png": (score_page, {}),
    "manuscript_uneven_lighting.png": (manuscript_uneven, {}),
    "clean_typed_document.jpg": (clean_typed, {"quality": 88}),
    "chant_fragment.tif": (chant_fragment, {"compression": "tiff_deflate"}),
}


def generate(output_dir: Path = DEFAULT_OUTPUT, *, overwrite: bool = True) -> list[Path]:
    """Write every sample into ``output_dir`` and return their paths (deterministic)."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for index, (name, (factory, save_kwargs)) in enumerate(SAMPLES.items()):
        path = output_dir / name
        if overwrite or not path.exists():
            image = factory(np.random.default_rng(SEED + index))
            image.save(path, **save_kwargs)
        written.append(path)
    return written


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    for path in generate(out):
        with Image.open(path) as img:
            print(f"  {path.name:34s} {img.format:5s} {img.mode:4s} {img.width}x{img.height}")
    print(f"Wrote {len(SAMPLES)} sample images to {out}")


if __name__ == "__main__":
    main()
