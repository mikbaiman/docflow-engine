# docflow-engine

🧩 Node-based document image processing pipelines (DAG) with a pluggable Python engine & CPU AI inference.
| 🧩 Pipelines visuales basados en nodos (DAG) para procesamiento de imágenes de documentos con motor extensible en Python e inferencia IA en CPU.

Inspired by DDMAL's [Rodan](https://github.com/DDMAL/Rodan): compose document-image workflows on a
visual canvas, run them over a batch of scans, and inspect every intermediate result.

- **Visual DAG editor**: React Flow canvas with colour-coded, typed ports. Incompatible ports can't be wired.
- **Auto-generated inspector**: every node's parameter form is rendered from its Pydantic JSON Schema.
- **Batch execution**: upload many JPEG/PNG/TIFF pages, run the pipeline over all of them, watch per-node progress, and preview any intermediate output.
- **Content-addressed step cache**: change one slider and only the downstream nodes re-run.
- **Drop-in plugins**: put a Python file in `backend/plugins/` and it shows up in the API and the UI.
  No core, API or frontend changes. See [CONTRIBUTING_PLUGINS.md](CONTRIBUTING_PLUGINS.md).
- **CPU-first AI**: reference ONNX Runtime segmentation plugin, no GPU required.

---

## Quickstart

### Docker (one command)

```bash
cp .env.example .env        # optional
docker compose up --build   # or: make docker-up
```

Open **http://localhost:8080**. The API is also exposed on http://localhost:8000 (OpenAPI docs at `/docs`).
Artifacts persist in the `artifacts` named volume. Stop the stack with `make docker-down`.

Hot-reload development inside containers (Vite on :5173, uvicorn `--reload` on :8000):

```bash
make docker-dev
```

### Local (uv + npm)

Prerequisites: [uv](https://docs.astral.sh/uv/) ≥ 0.13, Node ≥ 22.

```bash
make setup   # uv sync --locked + npm ci + .env
make dev     # backend :8000 + frontend :5173 (Vite proxies /api)
```

Open **http://localhost:5173**. On first launch the canvas contains an example pipeline:
upload a few page images in the **Batch** panel (bottom-left), then click **Run**.

### Everyday commands

| Command            | What it does                                          |
| ------------------ | ----------------------------------------------------- |
| `make test`        | `pytest` (backend) + strict `tsc` type check (frontend) |
| `make lint`        | Ruff lint + format check, ESLint                      |
| `make format`      | Ruff auto-fix + format                                |
| `make build`       | Production frontend build                             |
| `make docker-up` / `docker-down` | Start / stop the full stack             |
| `make help`        | List every target                                     |

---

## Architecture

```
docflow-engine/
├── backend/                     # Python 3.12 · FastAPI · uv (pyproject.toml + uv.lock)
│   ├── docflow/
│   │   ├── api/                 # HTTP layer only: routes for plugins, batches, pipelines, runs, artifacts
│   │   ├── core/
│   │   │   ├── ports.py         # port-type registry (IMAGE, IMAGE_RGB, PIXEL_MASK, JSON_DATA…), hierarchy, codecs
│   │   │   ├── processor.py     # BaseProcessor contract, Port, ProcessContext
│   │   │   ├── registry.py      # PluginRegistry: auto-discovery + manifests
│   │   │   ├── graph.py         # validation (types, required inputs, configs) + topological sort
│   │   │   ├── executor.py      # per-item DAG execution with content-addressed caching
│   │   │   ├── runs.py          # async run orchestration (worker pool, progress state)
│   │   │   └── batches.py       # upload validation & storage
│   │   ├── schemas/             # Pydantic API/data models
│   │   ├── storage/             # ArtifactStore interface + local filesystem implementation
│   │   └── config.py            # 12-factor settings (DOCFLOW_* env vars)
│   ├── plugins/                 # ⬅ drop-in processing steps (files or packages)
│   └── tests/
├── frontend/                    # React 19 · TypeScript (strict) · Vite · Tailwind v4 · React Flow
│   └── src/
│       ├── components/{canvas,sidebar,inspector,batch,layout,ui}/
│       ├── hooks/               # catalog loading, validation, run polling, connection rules
│       ├── store/               # zustand stores: catalog, pipeline (persisted), run
│       ├── services/api.ts      # the only module that knows API URLs
│       ├── lib/                 # JSON-Schema → form fields, port compatibility, pipeline (de)serialisation
│       └── types/               # mirrors of the backend schemas
├── docker-compose.yml           # backend + nginx frontend + shared artifacts volume
├── docker-compose.dev.yml       # hot-reload overlay
└── Makefile
```

### How a run works

1. The UI sends the graph (`PipelineSpec`: nodes + typed edges) and a `batch_id` to `POST /api/runs`.
2. `graph.compile_pipeline` validates plugin ids, configs (via each plugin's Pydantic model), port-type compatibility,
   required inputs, single-connection inputs and acyclicity, then computes a topological order.
3. `RunManager` executes the run on a worker thread pool. For **each batch item**, `PipelineExecutor` walks the
   nodes in order. Each step's cache key is `sha256(plugin id, version, config, input artifact ids)`. On a
   hit it reuses the stored outputs. Otherwise it calls `process()` and stores every output in the
   content-addressed `ArtifactStore`.
4. The UI polls `GET /api/runs/{id}` for per-item/per-node status and loads previews from
   `GET /api/artifacts/{id}/preview`.

### Port types

| Type              | Parent            | Used for                          |
| ----------------- | ----------------- | --------------------------------- |
| `IMAGE`           | –                 | any raster image (mode preserved) |
| `IMAGE_RGB`       | `IMAGE`           | 3-channel 8-bit                   |
| `IMAGE_GRAYSCALE` | `IMAGE`           | 1-channel 8-bit                   |
| `IMAGE_BINARY`    | `IMAGE_GRAYSCALE` | black & white (0/255)             |
| `PIXEL_MASK`      | –                 | per-pixel class ids (colourised in previews) |
| `JSON_DATA`       | –                 | structured data                   |

An output can feed an input of the same type **or any ancestor** (an `IMAGE_RGB` can feed an `IMAGE` input, but
not the reverse). Plugins may register new types with `register_port_type(...)`. The UI receives the full
type table, colours and hierarchy from `GET /api/plugins`.

### Built-in plugins

| Plugin | In → Out | Notes |
| --- | --- | --- |
| **Batch Image Loader** (`image_loader`) | – → `IMAGE` | Source node; JPEG/PNG/TIFF/BMP/WebP, EXIF orientation, 16-bit TIFF normalisation |
| **RGB PNG Converter** (`rgb_png_converter`) | `IMAGE` → `IMAGE_RGB` | Flattens alpha onto white/black |
| **Binarization** (`binarization`) | `IMAGE` → `IMAGE_BINARY`, `JSON_DATA` | Global threshold (0–255, default 128) or Otsu, invert |
| **AI Segmentation (Template)** (`ai_segmentation`) | `IMAGE_RGB` → `PIXEL_MASK`, `IMAGE_RGB` overlay | ONNX Runtime CPU reference plugin, see below |

The segmentation template ships **without weights**. It procedurally builds a tiny ONNX network on first use.
To run a real model, set `DOCFLOW_SEGMENTATION_MODEL=/path/model.onnx` (or place `model.onnx` in
`backend/plugins/ai_segmentation/`) using the I/O contract documented in
[`model.py`](backend/plugins/ai_segmentation/model.py).

### Configuration

All backend settings are environment variables with the `DOCFLOW_` prefix (see [`.env.example`](.env.example)
and [`config.py`](backend/docflow/config.py)): storage dir, plugin dirs (comma-separated), CORS origins, upload
limit, worker count, log level.

### API

| Method & path | Purpose |
| --- | --- |
| `GET /api/plugins` · `POST /api/plugins/reload` | Plugin manifests, port types, load errors · rescan plugin dirs |
| `POST /api/batches` · `GET /api/batches/{id}` | Upload images (multipart `files`) |
| `POST /api/pipelines/validate` | Static validation + execution order |
| `POST /api/runs` · `GET /api/runs/{id}` | Start a run · poll progress |
| `GET /api/artifacts/{id}` · `/preview?size=` | Raw artifact · browser-friendly PNG preview |

Interactive docs: http://localhost:8000/docs.

### Designed for what comes next

- **Human-in-the-loop nodes** (e.g. a Pixel.js-style labeller): `BaseProcessor.execution_mode` and the
  `waiting` node status are reserved. Artifacts are immutable and addressable by id, so an interactive
  node can pause, hand its inputs to a web UI and resume with the user's output.
- **Remote GPU workers / training**: the engine only talks to the `ArtifactStore` interface (swap in S3/MinIO)
  and executes per item, so a remote executor can claim `(run, item, node)` jobs without touching the DAG logic.
