from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from docflow.config import BACKEND_ROOT, Settings
from docflow.core.batches import BatchService, UploadedFile
from docflow.core.registry import PluginRegistry
from docflow.schemas.pipeline import EdgeSpec, NodeSpec, PipelineSpec
from docflow.storage.local import LocalArtifactStore

PLUGIN_DIR = BACKEND_ROOT / "plugins"


def make_page(width: int = 120, height: int = 80, mode: str = "RGB") -> Image.Image:
    """Synthetic 'document': light paper with a dark block of 'text'."""
    arr = np.full((height, width, 3), 235, dtype=np.uint8)
    arr[20:50, 30:90] = 25
    img = Image.fromarray(arr)
    return img.convert(mode) if mode != "RGB" else img


def encode(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def linear_pipeline(threshold: int = 128) -> PipelineSpec:
    return PipelineSpec(
        nodes=[
            NodeSpec(id="load", plugin="image_loader"),
            NodeSpec(id="rgb", plugin="rgb_png_converter"),
            NodeSpec(id="bin", plugin="binarization", config={"threshold": threshold}),
        ],
        edges=[
            EdgeSpec(source="load", source_port="image", target="rgb", target_port="image"),
            EdgeSpec(source="rgb", source_port="image", target="bin", target_port="image"),
        ],
    )


@pytest.fixture(scope="session")
def registry() -> PluginRegistry:
    reg = PluginRegistry([PLUGIN_DIR]).discover()
    assert not reg.errors, reg.errors
    return reg


@pytest.fixture
def store(tmp_path: Path) -> LocalArtifactStore:
    return LocalArtifactStore(tmp_path / "data")


@pytest.fixture
def batches(store: LocalArtifactStore) -> BatchService:
    return BatchService(store, max_file_bytes=10 * 1024 * 1024)


@pytest.fixture
def batch(batches: BatchService):
    return batches.create(
        [
            UploadedFile("page1.png", encode(make_page())),
            UploadedFile("page2.jpg", encode(make_page(mode="RGB"), "JPEG")),
            UploadedFile("page3.tif", encode(make_page(mode="L"), "TIFF")),
        ]
    )


EXAMPLES_DIR = BACKEND_ROOT.parent / "examples"


@pytest.fixture(scope="session")
def samples_dir(tmp_path_factory) -> Path:
    """The synthetic sample images, generated once per test session into a temp dir."""
    from docflow.core.examples import ExampleService

    out = tmp_path_factory.mktemp("sample_images")
    ExampleService(EXAMPLES_DIR, out, batches=None).seed_samples()  # type: ignore[arg-type]
    return out


@pytest.fixture
def settings(tmp_path: Path, samples_dir: Path) -> Settings:
    return Settings(
        storage_dir=tmp_path / "api-data",
        plugin_dirs=[PLUGIN_DIR],
        examples_dir=EXAMPLES_DIR,
        samples_dir=samples_dir,
        seed_examples=False,
        max_workers=1,
    )
