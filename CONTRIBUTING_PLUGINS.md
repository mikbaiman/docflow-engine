# Writing a docflow plugin

A plugin is **one Python file (or package) in `backend/plugins/`**. On start-up (or when you press ↻ in the
Node palette, which calls `POST /api/plugins/reload`) the `PluginRegistry` imports it and registers every
`BaseProcessor` subclass it finds. Its manifest is published at `GET /api/plugins`, and the UI turns it
into a palette entry, a node with typed ports and an inspector form.

You never edit the engine, the API or the frontend.

## 1. Minimal example: drop this file in and it appears in the UI

`backend/plugins/median_denoise.py`:

<!-- docs-example:start (this block is executed by backend/tests/test_docs_example.py) -->
```python
from typing import Literal

from PIL import ImageFilter
from pydantic import BaseModel, ConfigDict, Field

from docflow.core import BaseProcessor, Port, PortType, ProcessContext


class MedianConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    size: Literal[3, 5, 7] = Field(3, title="Kernel size", description="Larger removes more speckle.")
    passes: int = Field(1, ge=1, le=5, title="Passes")


class MedianDenoise(BaseProcessor[MedianConfig]):
    id = "median_denoise"            # unique, stable identifier (used in saved pipelines)
    name = "Median Denoise"          # shown in the palette
    category = "Preprocessing"       # palette group
    description = "Removes salt-and-pepper noise with a median filter."
    icon = "sparkles"                # any https://lucide.dev icon name
    version = "1.0.0"                # bump to invalidate cached results

    inputs = [Port("image", PortType.IMAGE, label="Image")]
    outputs = [Port("image", PortType.IMAGE, label="Denoised")]
    config_model = MedianConfig

    def process(self, inputs, config: MedianConfig, context: ProcessContext):
        image = inputs["image"]
        for _ in range(config.passes):
            image = image.filter(ImageFilter.MedianFilter(config.size))
        return {"image": image}
```
<!-- docs-example:end -->

Press ↻ in the palette (or restart the backend). **Median Denoise** now appears under *Preprocessing*.
Its inspector shows a segmented *Kernel size* control (3 / 5 / 7) and a *Passes* slider (1–5),
both generated from `MedianConfig`.

## 2. The contract

| Attribute | Required | Meaning |
| --- | --- | --- |
| `id` | ✅ | Unique id. Changing it breaks saved pipelines. |
| `name` | ✅ | Display name. |
| `category`, `description`, `icon` | – | Palette grouping, tooltip, [lucide](https://lucide.dev/icons) icon. |
| `inputs` / `outputs` | outputs ✅ | `Port(name, type, label=None, description="", optional=False)`. Source nodes have `inputs = []`. |
| `config_model` | – | Pydantic model of the tunable parameters (default: none). |
| `version` | – | Part of the step-cache key. Bump it when the algorithm changes. |
| `cacheable` | – | Set `False` for non-deterministic steps. |
| `interactive`, `interaction_kind`, `editor_ports`, `response_ports` | – | Human-in-the-loop nodes, see §5. |
| `provides_batch` | – | Source nodes that create the run's batch themselves (IIIF), see §6. |
| `execution_mode` | – | `"local"` today. `"remote"` is reserved for future GPU-worker nodes. |

`process(inputs, config, context) -> dict`:

- `inputs` is keyed by input port name. Images arrive as `PIL.Image.Image`, `JSON_DATA` as plain Python data.
  Optional inputs that are not connected are absent.
- `config` is an already validated instance of your `config_model`.
- `context` carries `run_id`, `node_id`, `item_id`, a private scratch `work_dir`, a `logger`, and `source`
  (the current batch item, which source nodes read from).
- Return a dict keyed by output port name. Optional outputs may be omitted. Unknown keys are an error.
- Raise an exception to fail the step for that item: the error is shown in the UI and downstream steps are skipped.

The engine creates **one instance per plugin** and may call `process` from several threads at once.
Keep per-call state local.

## 3. Parameters → UI controls

The inspector renders each field of `config_model.model_json_schema()`:

| Pydantic field | Control |
| --- | --- |
| `int` / `float` with `ge` **and** `le` | slider + numeric input (step = `multiple_of`, `x-step`, or 1 / 0.01) |
| `int` / `float` without both bounds | numeric input |
| `Literal[...]` or `Enum` | segmented control (≤ 4 options) or dropdown |
| `bool` | toggle |
| `str` | text input (`json_schema_extra={"x-widget": "textarea"}` for a multi-line editor) |

`title` becomes the label, `description` the help text, and `default` the reset target. Optional UI hints go
in `json_schema_extra`:

```python
threshold: int = Field(128, ge=0, le=255,
                       json_schema_extra={"x-visible-if": {"method": "global"}})  # conditional field
confidence: float = Field(0.5, ge=0, le=1, json_schema_extra={"x-step": 0.05})   # slider step
```

## 4. Port types & compatibility

Use the built-ins from `docflow.core.PortType`: `IMAGE`, `IMAGE_RGB`, `IMAGE_GRAYSCALE`,
`IMAGE_BINARY`, `PIXEL_MASK`, `JSON_DATA`, `GLYPH_COLLECTION`, `XML_DOCUMENT`, `ARCHIVE_ZIP`.
For text and binary outputs, return a `str` (XML) or `bytes` (zip). An output may feed an input of the same type or any **ancestor**
(`IMAGE_BINARY → IMAGE_GRAYSCALE → IMAGE`). Declare the *most specific* type you produce and the *most
general* type you accept.

Need a new kind of data? Register it from your plugin module and it gets a colour on the canvas automatically:

```python
from docflow.core import PortType, PortTypeInfo, register_port_type

register_port_type(PortTypeInfo("DEPTH_MAP", "Depth map", "#0ea5e9", parent=PortType.IMAGE))
```

`PortTypeInfo` also takes a `codec` (how values are stored, PNG by default) and an optional `preview`
function used by the artifact viewer.

## 5. Human-in-the-loop (interactive) nodes

An interactive node pauses **its own branch, per document**, until a person answers in the browser.
Other branches keep running. The contract has three parts:

1. `prepare_interaction(inputs, config, context)` returns the values the editor needs, typed by `editor_ports`.
2. The browser posts values for `response_ports` back.
3. `process()` then runs with them in `context.user_input`.

```python
class MyRefiner(BaseProcessor[Cfg]):
    id = "my_refiner"; name = "My refiner"
    inputs = [Port("image", PortType.IMAGE_RGB), Port("mask", PortType.PIXEL_MASK, optional=True)]
    outputs = [Port("mask", PortType.PIXEL_MASK)]

    interactive = True
    cacheable = False                      # required: the answer is not part of the cache key
    interaction_kind = "mask_editor"       # which frontend editor opens
    editor_ports = [Port("image", PortType.IMAGE_RGB), Port("mask", PortType.PIXEL_MASK)]
    response_ports = [Port("mask", PortType.PIXEL_MASK)]

    def needs_input(self, inputs, config):  # optional: e.g. an auto-accept switch
        return True

    def prepare_interaction(self, inputs, config, context):
        return {"image": inputs["image"], "mask": inputs.get("mask") or blank_like(inputs["image"])}

    def interaction_params(self, config):   # optional hints for the editor (JSON)
        return {"label": "staff", "color": "#3b82f6"}

    def process(self, inputs, config, context):
        return {"mask": to_class_ids(context.user_input["mask"])}  # decoded with the port's codec
```

The bundled `mask_editor` sends the mask as an **RGBA PNG** (painted pixels are opaque). Use
`to_binary_mask()` from `plugins/interactive_mask_refiner.py` to turn it into class ids. Downstream caching
still works, because the refined mask is stored by content, so an identical answer reuses downstream results.

**A new kind of editor** (say, a class picker) needs a plugin with `interaction_kind = "class_picker"` and a
React component registered in `frontend/src/components/hitl/editorRegistry.ts`. The component receives the
payload artifact refs and `onSubmit(fields)`. Nothing else in the engine or the UI changes.

## 6. Batch-providing sources

A source node can *define* the batch instead of reading uploads, as the IIIF importer does. Set
`provides_batch = True`, keep `inputs = []`, and implement `fetch_batch(config, context) -> list[FetchedFile]`.
It runs once per run, before any document is processed:

```python
from docflow.core import BatchFetchContext, FetchedFile

def fetch_batch(self, config, context: BatchFetchContext):
    return [FetchedFile("page_001.jpg", download(url)) for url in my_urls(config)]

def process(self, inputs, config, context):        # then once per page, like the Image Loader
    return {"image": Image.open(context.source.path).convert("RGB")}
```

A pipeline may contain one such node. The UI then offers **Import & run** without requiring uploads.
Respect `context.max_file_bytes` when you download.

## 7. Packages and ML models

For anything larger than a file, use a package. Relative imports work:

```
backend/plugins/my_model/
├── __init__.py      # the BaseProcessor subclass
├── model.py         # loading / pre- & post-processing
└── model.onnx       # weights (git-ignored; mount or download in deployment)
```

Load heavy resources once in `setup()`, which runs lazily before the first `process` call. Then reuse them:

```python
def setup(self) -> None:
    self.session = onnxruntime.InferenceSession(path, providers=["CPUExecutionProvider"])
```

[`plugins/ai_segmentation/`](backend/plugins/ai_segmentation) is the reference blueprint. It follows the
preprocess → CPU inference → postprocess structure, outputs a `PIXEL_MASK` of class ids plus an RGB
overlay, and resolves its model from an env var, a bundled file, or a procedural demo network. A
PyTorch model works the same way: `torch.load(...).eval()` in `setup()`, then `with torch.inference_mode():`
in `process()`.

Add any third-party dependency with `cd backend && uv add <package>`. If an import fails, the registry skips
the plugin and lists it (with the error) in the palette rather than crashing the server.

## 8. Testing your plugin

```python
from docflow.core.processor import ProcessContext

def test_median(registry, tmp_path):
    proc = registry.get("median_denoise")
    out = proc.process({"image": my_image}, proc.parse_config({"size": 5}),
                       ProcessContext(run_id="r", node_id="n", item_id="i", work_dir=tmp_path))
    assert out["image"].size == my_image.size
```

To try a new node on realistic input, load an example from **Examples ▾**, wire your node in, and click
**Use 4 sample images** in the Batch panel. You can also add a preset of your own: drop a JSON file into
`examples/workflows/`. It has the same shape as the existing ones (`id`, `name`, `description`,
`pipeline`), and it is served by `GET /api/examples` and listed in the UI automatically.

For plugins that hit the network, point them at a local `http.server` in your test, as
`tests/test_iiif.py` does with a mock IIIF server. Then the suite never depends on the internet.

Run `make test` and `make lint` before opening a PR.
