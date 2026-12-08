# docflow-engine

🧩 Node-based document image processing pipelines (DAG) with a pluggable Python engine & CPU AI inference.
| 🧩 Pipelines visuales basados en nodos (DAG) para procesamiento de imágenes de documentos con motor extensible en Python e inferencia IA en CPU.

Inspired by DDMAL's [Rodan](https://github.com/DDMAL/Rodan). Build document-image workflows by wiring
nodes on a canvas, run them over a batch of scans, and inspect every intermediate image.

## Highlights

- **Visual DAG editor**: a React Flow canvas with colour-coded, typed ports. While you drag a wire, only
  compatible ports light up, and incompatible ones can't be connected.
- **Auto-generated inspector**: each node's parameter form (sliders, dropdowns, toggles, reset-to-default)
  is rendered from the plugin's Pydantic JSON Schema.
- **Batch execution**: upload many JPEG/PNG/TIFF pages (or use the bundled samples), run the pipeline over
  all of them, watch per-node progress, and open any intermediate output in a viewer.
- **Smart step cache**: change one slider and only the nodes downstream of it re-run.
- **Drop-in plugins**: add a Python file to `backend/plugins/` and it appears in the API and the UI.
  No engine, API or frontend changes. See [CONTRIBUTING_PLUGINS.md](CONTRIBUTING_PLUGINS.md).
- **CPU-first AI**: a reference ONNX Runtime segmentation plugin that needs no GPU.
- **Ready-made examples**: synthetic sample documents plus two one-click example workflows.

---

## Quickstart

### Option A: Docker Compose (recommended, one command)

You need Docker with Compose v2.

```bash
git clone <this repo> && cd docflow-engine
docker compose up --build        # or: make docker-up  (runs in the background)
```

When the logs settle, open **http://localhost:8080**.

- The sample images are generated automatically into the `artifacts` volume on first start.
- The API is also exposed at http://localhost:8000. Interactive API docs are at http://localhost:8000/docs.
- To stop the stack, run `make docker-down` (or press `Ctrl+C`). Your uploads and results stay in the `artifacts` volume.

For development with hot reload inside containers (Vite on :5173, uvicorn `--reload` on :8000):

```bash
make docker-dev
```

### Option B: Local development (uv + npm)

You need [uv](https://docs.astral.sh/uv/) ≥ 0.13 (it installs Python 3.12 for you) and Node.js ≥ 22.

```bash
make setup    # uv sync --locked, npm ci, copy .env.example -> .env, generate sample images
make dev      # backend on :8000 + frontend on :5173 (Ctrl+C stops both)
```

Open **http://localhost:5173**. Vite proxies `/api` to the backend.

### Check that everything works

```bash
make test                         # 55 backend tests (incl. both example workflows) + strict TS type check
make lint                         # Ruff + ESLint
make e2e                          # drives a RUNNING backend: runs both examples on the samples
make e2e URL=http://localhost:8080   # same, through the Docker/nginx frontend
```

---

## Walkthrough: your first run in 60 seconds

1. **Load a workflow.** Click **Examples ▾** in the top bar and pick a preset:
   - *Classic document binarization*: `Batch Image Loader → RGB PNG Converter → Binarization (Otsu)`.
   - *Branched comparison + AI segmentation*: `Loader → RGB` fanning out to **Binarization (Global 110)**,
     **Binarization (Otsu)** and **AI Segmentation** in parallel.
2. **Pick images.** In the **Batch** panel (bottom-left), click **Use 4 sample images**, or drop your own
   JPEG/PNG/TIFF files onto the upload box.
3. **Run.** Click **Run on 4**. Each node shows a live status badge (running → done/cached), a progress
   bar, and a thumbnail of its first output.
4. **Inspect.** Click a node to open the **Inspector** on the right. It shows the parameters, a gallery of
   that node's output for every image, and any errors. Click a thumbnail to open the **viewer**:
   - Use ← / → to move through the batch.
   - Switch between the node's outputs with the tabs (e.g. *Binary* image vs *Stats* JSON, or *Mask* vs *Overlay*).
   - Hold **Original** to compare with the uploaded page.
5. **Tweak and re-run.** Change, say, the threshold slider and click **Run** again. Only that node and
   anything downstream of it recomputes. The rest is served from the cache (**CACHED** badge).

### The sample images

`make seed-examples` (or backend start-up) runs [`examples/generate_samples.py`](examples/generate_samples.py),
a deterministic Pillow/NumPy script. The output goes to `examples/sample_images/` (git-ignored).

| File | What it tests |
| --- | --- |
| `score_page_01.png` | Music score: 5-line staves, clefs, noteheads, ledger lines, parchment tint and noise |
| `manuscript_uneven_lighting.png` | Aged page with a strong illumination gradient (see below) |
| `clean_typed_document.jpg` | High-contrast typed page **in JPEG**, exercising format conversion to RGB PNG |
| `chant_fragment.tif` | Square-note chant on a 4-line staff as a **grayscale TIFF** (1-channel input) |

Run the *Branched comparison* workflow and open `manuscript_uneven_lighting.png` in both Binarization nodes.
Both methods choose **one threshold for the whole page**:

- **Otsu** picks a threshold from the page histogram (≈146 here) and blacks out much of the darker half.
- The hand-tuned **Global 110** keeps more of it, but still fails in the dark bottom-right corner.

This is exactly the kind of page where adaptive or learned (AI) methods are needed. It's a good test
case for a future plugin.

---

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Frontend · React + TS + React Flow + Tailwind"]
        Palette[Node palette] --> Canvas[DAG canvas<br/>typed ports]
        Canvas --> Inspector[Schema-driven<br/>inspector]
        Batch[Batch panel] --> Run[Run + status polling]
        Run --> Viewer[Artifact viewer]
    end

    subgraph API["Backend · FastAPI"]
        Routes["/api/plugins · /examples · /batches<br/>/pipelines/validate · /runs · /artifacts"]
    end

    subgraph Core["core/"]
        Registry[PluginRegistry<br/>auto-discovery] --> Graph[graph.py<br/>validate + topo sort]
        Graph --> Exec[PipelineExecutor<br/>per item, cached]
        Runs[RunManager<br/>worker pool] --> Exec
    end

    Plugins[("backend/plugins/*<br/>BaseProcessor subclasses")] -. imported by .-> Registry
    Exec --> Store[("ArtifactStore<br/>content-addressed blobs<br/>+ step cache")]
    Browser <-- JSON / PNG --> Routes
    Routes --> Registry & Runs & Store
```

How a run works:

1. The UI sends the graph (`PipelineSpec`: nodes + typed edges) and a `batch_id` to `POST /api/runs`.
2. `graph.compile_pipeline` checks the graph before anything runs:
   - plugin ids exist,
   - each node's config is valid (via the plugin's Pydantic model),
   - connected ports have compatible types,
   - every required input is connected, and no input has more than one wire,
   - there are no cycles.

   It then computes a topological order.
3. `RunManager` executes the run on a worker thread pool. For **each image**, `PipelineExecutor` walks the
   nodes in order. A step's cache key is `sha256(plugin id, version, config, input artifact ids)`. On a cache
   hit, the stored outputs are reused. Otherwise it calls `process()` and stores each output in the
   content-addressed `ArtifactStore`.
4. The UI polls `GET /api/runs/{id}` for per-image, per-node status and loads previews from
   `GET /api/artifacts/{id}/preview`.

### Port types

| Type | Parent | Used for |
| --- | --- | --- |
| `IMAGE` | – | any raster image (mode preserved) |
| `IMAGE_RGB` | `IMAGE` | 3-channel 8-bit |
| `IMAGE_GRAYSCALE` | `IMAGE` | 1-channel 8-bit |
| `IMAGE_BINARY` | `IMAGE_GRAYSCALE` | black & white (0 / 255) |
| `PIXEL_MASK` | – | per-pixel class ids (colourised in previews) |
| `JSON_DATA` | – | structured data |

An output can feed an input of the same type **or any ancestor**. For example, `IMAGE_RGB` can feed an
`IMAGE` input, but not the reverse. Plugins can register new types, and the UI picks them up automatically.

### Built-in plugins

| Plugin | In → Out | Notes |
| --- | --- | --- |
| **Batch Image Loader** `image_loader` | – → `IMAGE` | Source node. Handles JPEG/PNG/TIFF/BMP/WebP, EXIF orientation and 16-bit TIFF normalisation |
| **RGB PNG Converter** `rgb_png_converter` | `IMAGE` → `IMAGE_RGB` | Flattens alpha onto a white or black background |
| **Binarization** `binarization` | `IMAGE` → `IMAGE_BINARY` + `JSON_DATA` stats | Global threshold (0–255, default 128) or Otsu, with an invert option |
| **AI Segmentation (Template)** `ai_segmentation` | `IMAGE_RGB` → `PIXEL_MASK` + RGB overlay | ONNX Runtime on CPU. The blueprint for research models |

The segmentation template ships **without weights**. On first use it builds a tiny demo ONNX network. To
run a real model, either:

- set `DOCFLOW_SEGMENTATION_MODEL=/path/model.onnx`, or
- drop `model.onnx` into `backend/plugins/ai_segmentation/`.

The model must follow the I/O contract documented in [`model.py`](backend/plugins/ai_segmentation/model.py).

---

## Project structure

```
docflow-engine/
├── backend/                         # Python 3.12 · FastAPI · managed with uv (pyproject.toml + uv.lock)
│   ├── docflow/
│   │   ├── api/                     # HTTP layer only (routes/)
│   │   ├── core/
│   │   │   ├── ports.py             # port-type registry, hierarchy, codecs, previews
│   │   │   ├── processor.py         # BaseProcessor contract, Port, ProcessContext
│   │   │   ├── registry.py          # PluginRegistry: auto-discovery + manifests
│   │   │   ├── graph.py             # validation + topological sort
│   │   │   ├── executor.py          # per-item DAG execution with step caching
│   │   │   ├── runs.py              # async run orchestration
│   │   │   ├── batches.py           # upload validation & storage
│   │   │   └── examples.py          # example workflows + sample seeding
│   │   ├── schemas/                 # Pydantic API/data models
│   │   ├── storage/                 # ArtifactStore interface + local filesystem implementation
│   │   ├── config.py                # 12-factor settings (DOCFLOW_* env vars)
│   │   └── main.py                  # app factory
│   ├── plugins/                     # ⬅ drop-in processing steps
│   ├── tests/                       # unit + integration tests (pytest)
│   └── Dockerfile                   # uv builder → slim non-root runtime (+ dev target)
├── frontend/                        # React 19 · TypeScript strict · Vite · Tailwind v4 · React Flow
│   ├── src/
│   │   ├── components/
│   │   │   ├── canvas/              # React Flow canvas, processor node, typed port handles
│   │   │   ├── sidebar/             # node palette
│   │   │   ├── inspector/           # schema-driven form, outputs gallery
│   │   │   ├── batch/               # uploader, artifact viewer
│   │   │   ├── layout/              # top bar, examples menu, collapsible side panels
│   │   │   └── ui/                  # small headless-style primitives
│   │   ├── hooks/                   # catalog loading, validation, run polling, connection rules
│   │   ├── store/                   # zustand: catalog, pipeline (persisted), run
│   │   ├── services/api.ts          # the only module that knows API URLs
│   │   ├── lib/                     # JSON Schema → fields, port compatibility, (de)serialisation
│   │   └── types/                   # mirrors of the backend schemas
│   ├── Dockerfile · nginx.conf      # Vite build → nginx (proxies /api)
├── examples/
│   ├── generate_samples.py          # synthetic document generator
│   ├── workflows/*.json             # example workflows (served by GET /api/examples)
│   ├── smoke_test.py                # end-to-end check of a running stack
│   └── sample_images/               # generated (git-ignored)
├── docker-compose.yml               # backend + frontend + shared `artifacts` volume
├── docker-compose.dev.yml           # hot-reload overlay
├── Makefile                         # make help
└── .env.example                     # every setting, documented
```

## Make targets

| Command | What it does |
| --- | --- |
| `make setup` | Install deps (uv + npm), create `.env`, generate sample images |
| `make dev` | Backend :8000 + frontend :5173 with hot reload |
| `make seed-examples` | (Re)generate the synthetic sample images |
| `make test` | pytest (incl. example-workflow integration tests) + `tsc --noEmit` |
| `make lint` / `make format` | Ruff + ESLint / Ruff auto-fix |
| `make e2e [URL=…]` | End-to-end check of a running stack |
| `make docker-up` / `make docker-down` | Start / stop the full stack |
| `make docker-dev` | Containerised hot-reload stack |
| `make clean` | Remove caches, build output and local artifact storage |

## Configuration

All backend settings are environment variables with the `DOCFLOW_` prefix. See [`.env.example`](.env.example)
and [`config.py`](backend/docflow/config.py) for the full list:

- storage directory and plugin directories,
- examples and samples directories, plus auto-seeding,
- CORS origins,
- upload size limit and worker count,
- log level.

## API

| Method & path | Purpose |
| --- | --- |
| `GET /api/plugins` · `POST /api/plugins/reload` | List plugin manifests, port types and load errors · rescan the plugin directories |
| `GET /api/examples` · `POST /api/examples/sample-batch` | List example workflows and sample images · create a batch from the samples |
| `POST /api/batches` · `GET /api/batches/{id}` | Upload images (multipart field `files`) · fetch a batch |
| `POST /api/pipelines/validate` | Static validation + execution order |
| `POST /api/runs` · `GET /api/runs/{id}` | Start a run · poll its progress |
| `GET /api/artifacts/{id}` · `/preview?size=` | Raw artifact · browser-friendly PNG preview |

## Designed for what comes next

- **Human-in-the-loop nodes** (e.g. a Pixel.js-style labeller): `BaseProcessor.execution_mode` and the
  `waiting` node status are reserved for this. Because artifacts are immutable and addressable by id, an
  interactive node can pause, hand its inputs to a web UI, and resume with the user's output.
- **Remote GPU workers and training**: the engine only talks to the `ArtifactStore` interface, so it can be
  swapped for S3/MinIO. Execution is per image, so a remote executor can claim `(run, item, node)` jobs
  without touching the DAG logic.
