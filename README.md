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
- **Human in the loop**: interactive nodes pause each document's branch until you fix the mask in a
  built-in Canvas editor. Independent branches keep running meanwhile.
- **Remote archives (IIIF)**: import page ranges from any IIIF Presentation v2/v3 manifest instead of uploading files.
- **Document reconstruction**: glyph extraction → rule-based structure mapping (JSON + XML) → per-document `.zip` bundles.
- **Shareable workflows**: export and import pipelines as JSON, to version-control them or send them to colleagues.
- **Ready-made examples**: synthetic sample documents plus three one-click example workflows.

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
make test                         # 83 backend tests (examples, HITL, IIIF mock server…) + strict TS type check
make lint                         # Ruff + ESLint
make e2e                          # drives a RUNNING backend: all examples, incl. answering HITL pauses
make e2e URL=http://localhost:8080   # same, through the Docker/nginx frontend
```

---

## Walkthrough: your first run in 60 seconds

1. **Load a workflow.** Click **Examples ▾** in the top bar and pick a preset:
   - *Classic document binarization*: `Batch Image Loader → RGB PNG Converter → Binarization (Otsu)`.
   - *Branched comparison + AI segmentation*: `Loader → RGB` fanning out to **Binarization (Global 110)**,
     **Binarization (Otsu)** and **AI Segmentation** in parallel.
   - *End-to-end document reconstruction*: `Segmentation → Interactive Mask Refiner → Glyph Extractor →
     Structure Mapper → Bundle Exporter`. See [Human in the loop](#human-in-the-loop-interactive-nodes) below.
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

## Human in the loop (interactive nodes)

Some steps need a person: correcting a segmentation, labelling a region. A plugin can declare
`interactive = True`. When a run reaches such a node, it **pauses that node for each document** with status
`awaiting_user_input`:

- Everything downstream of the paused node waits (`pending`).
- Nodes on **independent branches keep running**.

To answer the pauses:

1. Load *End-to-end document reconstruction*, use the sample images and click **Run**. After the segmentation
   step, the top bar shows **“4 need input · Review”** and the *Interactive Mask Refiner* node turns violet.
2. Click **Review** (or the node's badge, or a violet tile in the Inspector) to open the **mask editor**. It
   shows the page with the AI-proposed mask on top:
   - **Brush** `B` / **Eraser** `E`, brush size slider or `[` `]`.
   - **Layers**: toggle the page and the mask (`M`), plus a mask opacity slider.
   - **Zoom**: scroll, the +/− buttons, or `0` to fit. **Pan**: hold `Space`, or use the hand tool `H`.
   - **Undo** `Ctrl/⌘+Z`, **Reset** to the proposed mask, or **Clear**.
3. Click **Confirm & Resume Pipeline**. That document's branch continues (glyphs → structure → bundle), and the
   editor jumps to the next document waiting for review. Choosing **Later** keeps the run paused. Paused runs are
   persisted, so you can even restart the server and resume afterwards.
4. When every document is confirmed, select **Bundle Exporter** and click **Download all outputs (.zip)**.
   You get one folder per document with `image.png`, `mask.png`, `mask_preview.png`, `glyphs/`, `data.json`,
   `document.xml` and `manifest.json`.

For unattended batch runs, switch on **Auto-accept** in the refiner's parameters to skip the pause.
The API equivalent of *Confirm* is
`POST /api/runs/{run}/items/{item}/nodes/{node}/input` (multipart, one field per response port).

## Importing from a IIIF archive

Add **IIIF Manifest Importer** (palette → *Sources*) instead of uploading images:

1. Paste a **Presentation API manifest URL** (v2 or v3).
2. Optionally set **Start page** and **End page** (1-based, inclusive; `0` = last page), **Max width** (asks
   the IIIF Image API for a smaller rendition) and **Max pages**.
3. Click **Import & run**. The importer becomes the run's batch: it fetches the manifest, picks one image
   per canvas (preferring the IIIF Image service at full or `max` size), downloads the pages concurrently and
   feeds them into the pipeline as `IMAGE_RGB`.

Only `http(s)` URLs are accepted. The *server* downloads the files, so if untrusted users can reach the API,
put it behind an egress policy. The test suite uses a local mock IIIF server, so no internet access is needed.

## Sharing workflows (JSON)

- **Export** (top bar) downloads the current canvas as `<name>.json`: nodes, configs, wiring and layout.
  Commit it to git or send it to a colleague.
- **Import** loads such a file, a bare pipeline (`{"nodes": [...], "edges": [...]}`) or a preset from
  `examples/workflows/`. Nodes whose plugin isn't installed show up as *Missing plugin* rather than
  failing the import.
- To ship a workflow as a preset in the **Examples** menu, drop it into `examples/workflows/` with
  `id`, `name` and `description` fields and the graph under a `pipeline` key.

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
        Run --> Editor[Mask editor<br/>human in the loop]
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
3. `RunManager` executes the run on a worker thread pool. If the pipeline has a batch-providing source (IIIF),
   that node fetches the batch first. Then, for **each image**, `PipelineExecutor` walks the nodes in order.
   A step's cache key is `sha256(plugin id, version, config, input artifact ids, document name)`. On a cache
   hit, the stored outputs are reused. Otherwise it calls `process()` and stores each output in the
   content-addressed `ArtifactStore`. This is why, after you edit a parameter on node 3, nodes 1–2 come
   back as **CACHED**.
4. The executor is **resumable**:
   - An interactive node stores its editor payload as artifacts and parks itself in `awaiting_user_input`.
   - Submitting input re-enters `run_item` for that one document with the user's values. Finished nodes are
     kept, and the branch continues.
   - The run status is `awaiting_input` while nothing is running but users still have work to do.
5. The UI polls `GET /api/runs/{id}` for per-image, per-node status and loads previews from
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
| `GLYPH_COLLECTION` | – | glyph crops + boxes (zip, previewed as a contact sheet) |
| `XML_DOCUMENT` | – | structured XML |
| `ARCHIVE_ZIP` | – | downloadable bundle |

An output can feed an input of the same type **or any ancestor**. For example, `IMAGE_RGB` can feed an
`IMAGE` input, but not the reverse. Plugins can register new types, and the UI picks them up automatically.

### Built-in plugins

| Plugin | In → Out | Notes |
| --- | --- | --- |
| **Batch Image Loader** `image_loader` | – → `IMAGE` | Source node. Handles JPEG/PNG/TIFF/BMP/WebP, EXIF orientation and 16-bit TIFF normalisation |
| **RGB PNG Converter** `rgb_png_converter` | `IMAGE` → `IMAGE_RGB` | Flattens alpha onto a white or black background |
| **Binarization** `binarization` | `IMAGE` → `IMAGE_BINARY` + `JSON_DATA` stats | Global threshold (0–255, default 128) or Otsu, with an invert option |
| **AI Segmentation (Template)** `ai_segmentation` | `IMAGE_RGB` → `PIXEL_MASK` + RGB overlay | ONNX Runtime on CPU. The blueprint for research models |
| **IIIF Manifest Importer** `iiif_importer` | – → `IMAGE_RGB` | Batch-providing source: page ranges from IIIF v2/v3 manifests, concurrent downloads |
| **Interactive Mask Refiner** `interactive_mask_refiner` | `IMAGE_RGB` + `PIXEL_MASK`? → `PIXEL_MASK` | Human in the loop: pauses for the browser mask editor. Has an auto-accept option |
| **Glyph Extractor** `glyph_extractor` | `PIXEL_MASK` + `IMAGE_RGB` → `GLYPH_COLLECTION` + `JSON_DATA` | Connected components (SciPy), size filters, padding, reading order |
| **Structure Mapper** `structure_mapper` | `JSON_DATA` → `JSON_DATA` + `XML_DOCUMENT` | CSV/JSON geometric rules label elements, which are then grouped into lines or columns |
| **Bundle Exporter** `bundle_exporter` | any of image/mask/glyphs/JSON/XML → `ARCHIVE_ZIP` | Sink node: deterministic per-document `.zip` |

Grouping quality follows mask quality. On the dark corner of `manuscript_uneven_lighting.png`, the demo
segmentation model produces large blobs that merge neighbouring lines. Fixing those in the mask editor is
precisely what the refiner is for.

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
│   │   │   ├── hitl/                # interaction host + editor registry + Canvas mask editor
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
| `POST /api/runs` · `GET /api/runs/{id}` | Start a run (`batch_id` optional with a IIIF source) · poll its progress |
| `POST /api/runs/{run}/items/{item}/nodes/{node}/input` | Resume a node paused for human input (multipart) |
| `GET /api/runs/{run}/nodes/{node}/download` | Every output of one node, for the whole batch, as a single .zip |
| `GET /api/artifacts/{id}` · `/preview?size=` | Raw artifact · browser-friendly PNG preview |

## Designed for what comes next

- **More interactive editors** (e.g. a class labeller or a region classifier): add a plugin with a new
  `interaction_kind`, and one entry in `frontend/src/components/hitl/editorRegistry.ts`.
- **Remote GPU workers and training**: the engine only talks to the `ArtifactStore` interface, so it can be
  swapped for S3/MinIO. Execution is per image, so a remote executor can claim `(run, item, node)` jobs
  without touching the DAG logic.
