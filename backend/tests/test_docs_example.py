"""Keeps CONTRIBUTING_PLUGINS.md honest: its example must work as a real drop-in plugin."""

import re
from pathlib import Path

from docflow.config import BACKEND_ROOT
from docflow.core.processor import ProcessContext
from docflow.core.registry import PluginRegistry

from .conftest import make_page

GUIDE = BACKEND_ROOT.parent / "CONTRIBUTING_PLUGINS.md"


def test_contributing_example_is_a_working_plugin(tmp_path: Path):
    text = GUIDE.read_text()
    block = re.search(
        r"docs-example:start.*?```python\n(.*?)```.*?docs-example:end", text, re.DOTALL
    )
    assert block, "example block markers missing from CONTRIBUTING_PLUGINS.md"
    (tmp_path / "median_denoise.py").write_text(block.group(1))

    registry = PluginRegistry([tmp_path]).discover()
    assert registry.errors == []
    manifest = registry.manifest("median_denoise")
    assert manifest.config_schema["properties"]["size"]["enum"] == [3, 5, 7]

    proc = registry.get("median_denoise")
    ctx = ProcessContext(run_id="r", node_id="n", item_id="i", work_dir=tmp_path)
    out = proc.process({"image": make_page()}, proc.parse_config({"size": 5, "passes": 2}), ctx)
    assert out["image"].size == (120, 80)
