import numpy as np
from PIL import Image

from docflow.core.processor import ProcessContext

from .conftest import make_page


def ctx(tmp_path):
    return ProcessContext(run_id="r", node_id="n", item_id="i", work_dir=tmp_path)


def run(registry, plugin_id, tmp_path, image, **config):
    proc = registry.get(plugin_id)
    proc.ensure_setup()
    return proc.process({"image": image}, proc.parse_config(config), ctx(tmp_path))


def test_otsu_threshold_on_bimodal_image(registry, tmp_path):
    out = run(registry, "binarization", tmp_path, make_page(), method="otsu")
    assert 25 <= out["stats"]["threshold"] < 235
    arr = np.asarray(out["image"])
    assert arr[35, 60] == 0 and arr[5, 5] == 255


def test_global_threshold_and_invert(registry, tmp_path):
    out = run(registry, "binarization", tmp_path, make_page(), threshold=10, invert=True)
    assert out["stats"]["threshold"] == 10
    arr = np.asarray(out["image"])
    assert arr[35, 60] == 0  # 25 > 10 -> white, inverted -> black
    assert arr[5, 5] == 0


def test_rgb_converter_flattens_alpha(registry, tmp_path):
    rgba = Image.new("RGBA", (4, 4), (0, 0, 0, 0))
    out = run(registry, "rgb_png_converter", tmp_path, rgba, background="white")["image"]
    assert out.mode == "RGB" and out.getpixel((0, 0)) == (255, 255, 255)


def test_rgb_converter_handles_16bit(registry, tmp_path):
    arr = np.linspace(0, 65535, 16, dtype=np.uint16).reshape(4, 4)
    img = Image.fromarray(arr)
    out = run(registry, "rgb_png_converter", tmp_path, img)["image"]
    assert out.mode == "RGB"
    assert out.getpixel((0, 0)) == (0, 0, 0) and out.getpixel((3, 3)) == (255, 255, 255)


def test_segmentation_respects_confidence(registry, tmp_path):
    page = make_page()
    lax = run(registry, "ai_segmentation", tmp_path, page, confidence=0.0, inference_size=128)
    assert np.asarray(lax["mask"]).all()
    strict = run(registry, "ai_segmentation", tmp_path, page, confidence=1.0, inference_size=128)
    assert not np.asarray(strict["mask"]).any()
