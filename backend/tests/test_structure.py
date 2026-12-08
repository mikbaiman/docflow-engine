"""Glyph extraction, structure mapping, bundle export and the per-node download endpoint."""

from __future__ import annotations

import io
import json
import zipfile
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from docflow.core.codecs import GlyphCollectionCodec
from docflow.core.processor import ProcessContext
from docflow.main import create_app
from docflow.schemas.pipeline import EdgeSpec, NodeSpec, PipelineSpec

from .conftest import encode, make_page


def ctx(tmp_path, filename="page 1.png"):
    from docflow.core.processor import SourceItem

    return ProcessContext(
        run_id="r",
        node_id="n",
        item_id="i",
        work_dir=tmp_path,
        source=SourceItem("i", filename, "a" * 40, tmp_path / filename),
    )


def run(registry, plugin, tmp_path, inputs, **config):
    proc = registry.get(plugin)
    return proc.process(inputs, proc.parse_config(config), ctx(tmp_path))


@pytest.fixture
def two_line_page():
    """Mask with 2 lines: line 1 = three boxes (one a horizontal stroke), line 2 = two boxes."""
    mask = np.zeros((100, 200), dtype=np.uint8)
    mask[10:30, 10:25] = 1  # glyph a
    mask[12:28, 40:52] = 1  # glyph b
    mask[18:21, 70:150] = 1  # horizontal stroke
    mask[60:80, 15:30] = 1  # line 2, glyph c
    mask[62:78, 100:112] = 1  # line 2, glyph d
    mask[95:96, 190:191] = 1  # 1-px speck (filtered by min_area)
    image = Image.fromarray(np.where(mask[..., None] > 0, 20, 230).repeat(3, 2).astype(np.uint8))
    return Image.fromarray(mask), image


def test_glyph_extractor_boxes_reading_order(registry, tmp_path, two_line_page):
    mask, image = two_line_page
    out = run(registry, "glyph_extractor", tmp_path, {"mask": mask, "image": image}, padding=0)
    data = out["data"]
    assert data["count"] == 5 and data["image_size"] == [200, 100]
    boxes = [(g["x"], g["y"], g["width"], g["height"]) for g in data["glyphs"]]
    assert boxes == [
        (10, 10, 15, 20),
        (40, 12, 12, 16),
        (70, 18, 80, 3),
        (15, 60, 15, 20),
        (100, 62, 12, 16),
    ]
    assert [g["id"] for g in data["glyphs"]] == [0, 1, 2, 3, 4]
    assert out["glyphs"][0]["image"].size == (15, 20)
    assert data["glyphs"][0]["area"] == 300


def test_glyph_extractor_options(registry, tmp_path, two_line_page):
    mask, image = two_line_page
    out = run(
        registry,
        "glyph_extractor",
        tmp_path,
        {"mask": mask, "image": image},
        min_area=1,
        max_area=250,
        padding=3,
        transparent_background=True,
    )
    sizes = [(g["width"], g["height"]) for g in out["data"]["glyphs"]]
    assert (1, 1) in sizes and (80, 3) in sizes and (15, 20) not in sizes
    speck = next(g for g in out["glyphs"] if g["width"] == 1)
    assert speck["image"].mode == "RGBA" and speck["image"].size == (
        7,
        7,
    )  # 1 px + 3 px padding each side
    with pytest.raises(ValueError, match="differ in size"):
        run(registry, "glyph_extractor", tmp_path, {"mask": mask, "image": image.resize((10, 10))})


def test_glyph_collection_codec_roundtrip_is_deterministic(registry, tmp_path, two_line_page):
    mask, image = two_line_page
    glyphs = run(registry, "glyph_extractor", tmp_path, {"mask": mask, "image": image})["glyphs"]
    codec = GlyphCollectionCodec()
    blob = codec.encode(glyphs)
    assert blob == codec.encode(codec.decode(blob))
    assert [g["x"] for g in codec.decode(blob)] == [g["x"] for g in glyphs]


def test_structure_mapper_groups_and_labels(registry, tmp_path, two_line_page):
    mask, image = two_line_page
    data = run(registry, "glyph_extractor", tmp_path, {"mask": mask, "image": image}, padding=0)[
        "data"
    ]
    out = run(registry, "structure_mapper", tmp_path, {"data": data})
    doc = out["document"]
    assert [len(g["elements"]) for g in doc["groups"]] == [3, 2]
    assert doc["label_counts"] == {"element": 4, "horizontal_stroke": 1}
    assert doc["groups"][0]["bbox"] == {"x": 10, "y": 10, "width": 140, "height": 20}

    root = ET.fromstring(out["xml"].split("?>", 1)[1])
    assert root.tag == "document" and root.get("source") == "page 1.png"
    assert [len(line) for line in root.findall("line")] == [3, 2]
    assert root.find("line/element[@label='horizontal_stroke']").get("width") == "80"


def test_structure_mapper_json_rules_and_columns(registry, tmp_path, two_line_page):
    mask, image = two_line_page
    data = run(registry, "glyph_extractor", tmp_path, {"mask": mask, "image": image}, padding=0)[
        "data"
    ]
    rules = json.dumps([{"label": "tall", "max_aspect": 0.9}, {"label": "wide", "min_aspect": 2}])
    out = run(
        registry,
        "structure_mapper",
        tmp_path,
        {"data": data},
        rules=rules,
        group_by="column",
        group_element="column",
        root_element="page",
        default_label="other",
    )
    assert out["document"]["label_counts"] == {"tall": 4, "wide": 1}
    assert ET.fromstring(out["xml"].split("?>", 1)[1]).tag == "page"
    assert all(g["type"] == "column" for g in out["document"]["groups"])


def test_structure_mapper_rejects_bad_rules(registry):
    proc = registry.get("structure_mapper")
    for bad in ("label,nonsense\nx,1", '[{"min_width": 3}]', "{not json"):
        with pytest.raises(ValueError):
            proc.parse_config({"rules": bad})


def test_bundle_exporter_zip_contents(registry, tmp_path, two_line_page):
    mask, image = two_line_page
    ex = run(registry, "glyph_extractor", tmp_path, {"mask": mask, "image": image})
    st = run(registry, "structure_mapper", tmp_path, {"data": ex["data"]})
    inputs = {
        "image": image,
        "mask": mask,
        "glyphs": ex["glyphs"],
        "data": st["document"],
        "xml": st["xml"],
    }
    blob = run(registry, "bundle_exporter", tmp_path, inputs)["bundle"]
    names = set(zipfile.ZipFile(io.BytesIO(blob)).namelist())
    assert {
        "page_1/image.png",
        "page_1/mask.png",
        "page_1/mask_preview.png",
        "page_1/data.json",
        "page_1/document.xml",
        "page_1/glyphs/index.json",
        "page_1/manifest.json",
        "page_1/glyphs/glyph_00000.png",
    } <= names
    # deterministic bytes => downstream/content-addressed caching keeps working
    assert blob == run(registry, "bundle_exporter", tmp_path, inputs)["bundle"]
    with pytest.raises(ValueError, match="at least one"):
        run(registry, "bundle_exporter", tmp_path, {})


def e(s, t, sp="image", tp="image"):
    return EdgeSpec(source=s, source_port=sp, target=t, target_port=tp)


def test_reconstruction_chain_and_download_endpoint(settings):
    spec = PipelineSpec(
        nodes=[
            NodeSpec(id="load", plugin="image_loader"),
            NodeSpec(id="rgb", plugin="rgb_png_converter"),
            NodeSpec(id="seg", plugin="ai_segmentation", config={"inference_size": 128}),
            NodeSpec(id="glyphs", plugin="glyph_extractor"),
            NodeSpec(id="map", plugin="structure_mapper"),
            NodeSpec(id="bundle", plugin="bundle_exporter"),
        ],
        edges=[
            e("load", "rgb"),
            e("rgb", "seg"),
            e("seg", "glyphs", "mask", "mask"),
            e("rgb", "glyphs"),
            e("glyphs", "map", "data", "data"),
            e("rgb", "bundle"),
            e("glyphs", "bundle", "glyphs", "glyphs"),
            e("map", "bundle", "xml", "xml"),
        ],
    )
    with TestClient(create_app(settings)) as client:
        files = [("files", (f"doc {i}.png", encode(make_page()), "image/png")) for i in range(2)]
        batch = client.post("/api/batches", files=files).json()
        run_ = client.post(
            "/api/runs", json={"pipeline": spec.model_dump(), "batch_id": batch["id"]}
        ).json()
        for _ in range(300):
            run_ = client.get(f"/api/runs/{run_['id']}").json()
            if run_["status"] in ("completed", "failed"):
                break
        assert run_["status"] == "completed"

        glyph_ref = run_["items"][0]["nodes"]["glyphs"]["outputs"]["glyphs"]
        assert client.get(f"/api/artifacts/{glyph_ref['id']}/preview?size=128").status_code == 200
        xml_ref = run_["items"][0]["nodes"]["map"]["outputs"]["xml"]
        assert client.get(f"/api/artifacts/{xml_ref['id']}/preview").status_code == 400
        assert client.get(f"/api/artifacts/{xml_ref['id']}").text.startswith("<?xml")

        types = {t["id"]: t for t in client.get("/api/plugins").json()["port_types"]}
        assert types["GLYPH_COLLECTION"]["previewable"] and not types["XML_DOCUMENT"]["previewable"]

        resp = client.get(f"/api/runs/{run_['id']}/nodes/bundle/download")
        assert resp.status_code == 200 and resp.headers["content-type"] == "application/zip"
        names = zipfile.ZipFile(io.BytesIO(resp.content)).namelist()
        assert "doc_0/manifest.json" in names and "doc_1/document.xml" in names
        assert not any(n.endswith(".zip") for n in names)  # bundles merged, not nested

        per_port = client.get(f"/api/runs/{run_['id']}/nodes/map/download")
        assert set(zipfile.ZipFile(io.BytesIO(per_port.content)).namelist()) == {
            "doc_0/document.json",
            "doc_0/xml.xml",
            "doc_1/document.json",
            "doc_1/xml.xml",
        }
        assert client.get(f"/api/runs/{run_['id']}/nodes/nope/download").status_code == 404
