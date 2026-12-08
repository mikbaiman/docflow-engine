from pathlib import Path

from docflow.core.registry import PluginRegistry

DROP_IN = """
from pydantic import BaseModel, Field
from PIL import ImageOps
from docflow.core import BaseProcessor, Port, PortType


class Cfg(BaseModel):
    strength: int = Field(3, ge=1, le=10)


class Invert(BaseProcessor[Cfg]):
    id = "test_invert"
    name = "Invert"
    inputs = [Port("image", PortType.IMAGE_GRAYSCALE)]
    outputs = [Port("image", PortType.IMAGE_GRAYSCALE)]
    config_model = Cfg

    def process(self, inputs, config, context):
        return {"image": ImageOps.invert(inputs["image"])}
"""


def test_builtin_plugins_discovered(registry):
    assert {"image_loader", "rgb_png_converter", "binarization", "ai_segmentation"} <= set(
        registry.ids()
    )


def test_manifest_exposes_ports_and_schema(registry):
    manifest = registry.manifest("binarization")
    assert manifest.inputs[0].type == "IMAGE"
    assert manifest.outputs[0].type == "IMAGE_BINARY"
    threshold = manifest.config_schema["properties"]["threshold"]
    assert (threshold["default"], threshold["minimum"], threshold["maximum"]) == (128, 0, 255)


def test_drop_in_plugin_is_registered(tmp_path: Path):
    (tmp_path / "invert.py").write_text(DROP_IN)
    reg = PluginRegistry([tmp_path]).discover()
    assert reg.ids() == ["test_invert"]
    assert reg.manifest("test_invert").config_schema["properties"]["strength"]["maximum"] == 10


def test_package_plugin_with_relative_import(tmp_path: Path):
    pkg = tmp_path / "pkgplugin"
    pkg.mkdir()
    (pkg / "helpers.py").write_text("NAME = 'From helper'\n")
    (pkg / "__init__.py").write_text(
        DROP_IN.replace('name = "Invert"', "name = NAME").replace(
            "from docflow.core", "from .helpers import NAME\nfrom docflow.core"
        )
    )
    reg = PluginRegistry([tmp_path]).discover()
    assert reg.manifest("test_invert").name == "From helper"


def test_broken_plugin_is_reported_not_fatal(tmp_path: Path):
    (tmp_path / "good.py").write_text(DROP_IN)
    (tmp_path / "bad.py").write_text("import does_not_exist_anywhere\n")
    (tmp_path / "_private.py").write_text("raise SystemExit")  # ignored
    reg = PluginRegistry([tmp_path]).discover()
    assert reg.ids() == ["test_invert"]
    assert [e.source for e in reg.errors] == ["bad.py"]
    assert "ModuleNotFoundError" in reg.errors[0].error


def test_rediscover_picks_up_new_files(tmp_path: Path):
    reg = PluginRegistry([tmp_path]).discover()
    assert reg.ids() == []
    (tmp_path / "invert.py").write_text(DROP_IN)
    assert reg.discover().ids() == ["test_invert"]
