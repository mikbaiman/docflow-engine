"""IIIF Manifest Importer - ingest pages of a remote archive via the IIIF Presentation API.

A *batch-providing* source node: instead of reading uploads, the run's batch is the list of
canvases of a IIIF Presentation manifest (v2 or v3), optionally restricted to a page range.
Page images are downloaded concurrently and every page flows through the pipeline as an
``IMAGE_RGB`` artifact.

Security note: the server fetches the URL you provide. Only ``http(s)`` is allowed; deploy
behind an egress policy if untrusted users can reach the API.
"""

from __future__ import annotations

import asyncio
import json
import re
import urllib.request
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

from docflow.core import (
    BaseProcessor,
    BatchFetchContext,
    FetchedFile,
    Port,
    PortType,
    ProcessContext,
)
from docflow.core.imaging import open_first_frame, to_standard_mode

USER_AGENT = "docflow-engine IIIF importer"
TIMEOUT_S = 60


class IiifConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    manifest_url: str = Field(
        "",
        title="Manifest URL",
        description="IIIF Presentation API manifest (v2 or v3), e.g. https://…/manifest.json",
        max_length=2000,
    )
    start_page: int = Field(1, ge=1, le=100_000, title="Start page")
    end_page: int = Field(
        0, ge=0, le=100_000, title="End page", description="Inclusive. 0 = last page."
    )
    max_width: int = Field(
        0,
        ge=0,
        le=10_000,
        title="Max width (px)",
        description="Ask the image service for this width. 0 = full resolution.",
    )
    max_pages: int = Field(50, ge=1, le=500, title="Max pages", description="Safety limit.")
    concurrency: int = Field(4, ge=1, le=16, title="Parallel downloads")

    @field_validator("manifest_url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        value = value.strip()
        if value and urlparse(value).scheme not in ("http", "https"):
            raise ValueError("only http(s) manifest URLs are supported")
        return value


@dataclass(frozen=True)
class IiifPage:
    index: int  # 1-based canvas position
    label: str
    url: str


# --------------------------------------------------------------------------- parsing
def _label(value: Any, fallback: str) -> str:
    """v2: string / list / {"@value"}; v3: language map {"en": ["…"]}."""
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value:
        return _label(value[0], fallback)
    if isinstance(value, dict):
        if "@value" in value:
            return str(value["@value"])
        for texts in value.values():
            if texts:
                return _label(texts, fallback)
    return fallback


def _service_id(service: Any) -> str | None:
    if isinstance(service, list):
        service = service[0] if service else None
    if isinstance(service, dict):
        sid = service.get("id") or service.get("@id")
        return str(sid).rstrip("/") if sid else None
    return None


def _image_url(resource: dict, max_width: int, v3: bool) -> str | None:
    service = _service_id(resource.get("service"))
    if service:
        size = f"{max_width}," if max_width else ("max" if v3 else "full")
        return f"{service}/full/{size}/0/default.jpg"
    url = resource.get("id") or resource.get("@id")
    return str(url) if url else None


def parse_manifest(manifest: dict, max_width: int = 0) -> list[IiifPage]:
    """Extract one image URL per canvas from a IIIF Presentation v2 or v3 manifest."""
    context = json.dumps(manifest.get("@context", ""))
    v3 = "presentation/3" in context or ("items" in manifest and "sequences" not in manifest)
    pages: list[IiifPage] = []
    if v3:
        canvases = [c for c in manifest.get("items", []) if c.get("type") == "Canvas"]
        for i, canvas in enumerate(canvases, start=1):
            url = None
            for page in canvas.get("items", []):
                for anno in page.get("items", []):
                    body = anno.get("body", {})
                    body = body[0] if isinstance(body, list) and body else body
                    if isinstance(body, dict) and (url := _image_url(body, max_width, True)):
                        break
                if url:
                    break
            if url:
                pages.append(IiifPage(i, _label(canvas.get("label"), f"page {i}"), url))
    else:
        sequences = manifest.get("sequences") or [{}]
        for i, canvas in enumerate(sequences[0].get("canvases", []), start=1):
            images = canvas.get("images") or []
            resource = images[0].get("resource", {}) if images else {}
            if url := _image_url(resource, max_width, False):
                pages.append(IiifPage(i, _label(canvas.get("label"), f"page {i}"), url))
    if not pages:
        raise ValueError("manifest contains no canvases with images")
    return pages


def select_pages(pages: list[IiifPage], start: int, end: int, limit: int) -> list[IiifPage]:
    last = end or len(pages)
    if start > pages[-1].index:
        raise ValueError(f"start_page {start} is outside the manifest (1-{pages[-1].index})")
    if start > last:
        raise ValueError(f"start_page {start} is after end_page {last}")
    chosen = [p for p in pages if start <= p.index <= last]
    if not chosen:
        raise ValueError(f"page range {start}-{last} is outside the manifest (1-{len(pages)})")
    return chosen[:limit]


# --------------------------------------------------------------------------- HTTP
def http_get(url: str, max_bytes: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"{url} exceeds the {max_bytes // (1024 * 1024)} MB size limit")
    return data


async def _download_all(pages: list[IiifPage], max_bytes: int, concurrency: int) -> list[bytes]:
    semaphore = asyncio.Semaphore(concurrency)

    async def one(page: IiifPage) -> bytes:
        async with semaphore:
            return await asyncio.to_thread(http_get, page.url, max_bytes)

    return await asyncio.gather(*(one(p) for p in pages))


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:40] or "page"


class IiifImporter(BaseProcessor[IiifConfig]):
    id = "iiif_importer"
    name = "IIIF Manifest Importer"
    category = "Sources"
    description = (
        "Imports page images from a IIIF Presentation manifest (v2/v3) as the run's batch. "
        "Use instead of uploading files."
    )
    icon = "globe"
    inputs = []
    outputs = [Port("image", PortType.IMAGE_RGB, label="Page")]
    config_model = IiifConfig
    provides_batch = True

    def fetch_batch(self, config: IiifConfig, context: BatchFetchContext) -> list[FetchedFile]:
        if not config.manifest_url:
            raise ValueError("IIIF importer: set a manifest URL")
        manifest = json.loads(http_get(config.manifest_url, 20 * 1024 * 1024))
        pages = select_pages(
            parse_manifest(manifest, config.max_width),
            config.start_page,
            config.end_page,
            config.max_pages,
        )
        context.logger.info("downloading %d IIIF page(s) from %s", len(pages), config.manifest_url)
        blobs = asyncio.run(_download_all(pages, context.max_file_bytes, config.concurrency))
        return [
            FetchedFile(f"{p.index:04d}_{_slug(p.label)}.{_ext(blob)}", blob)
            for p, blob in zip(pages, blobs, strict=True)
        ]

    def process(self, inputs, config: IiifConfig, context: ProcessContext):
        if context.source is None:
            raise RuntimeError("IIIF importer needs a batch item")
        return {"image": to_standard_mode(open_first_frame(context.source.path)).convert("RGB")}


def _ext(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "png"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "tif"
    return "jpg"
