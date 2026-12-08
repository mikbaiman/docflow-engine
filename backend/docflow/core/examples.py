"""Example workflows (``examples/workflows/*.json``) and synthetic sample images.

The sample generator lives in ``examples/generate_samples.py`` so it can be run standalone; it is
imported here by path to seed the samples automatically when they are missing.
"""

from __future__ import annotations

import importlib.util
import logging
from pathlib import Path

from pydantic import ValidationError

from docflow.core.batches import BatchService, UploadedFile
from docflow.schemas.batch import Batch
from docflow.schemas.examples import ExampleCatalog, ExampleWorkflow, SampleImage

logger = logging.getLogger(__name__)

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


class SamplesUnavailableError(RuntimeError):
    pass


class ExampleService:
    def __init__(self, examples_dir: Path, samples_dir: Path, batches: BatchService) -> None:
        self.examples_dir = Path(examples_dir)
        self.samples_dir = Path(samples_dir)
        self.batches = batches

    # ------------------------------------------------------------- workflows
    def workflows(self) -> list[ExampleWorkflow]:
        directory = self.examples_dir / "workflows"
        out: list[ExampleWorkflow] = []
        for path in sorted(directory.glob("*.json")) if directory.is_dir() else []:
            try:
                out.append(ExampleWorkflow.model_validate_json(path.read_text()))
            except (ValidationError, OSError) as exc:
                logger.warning("skipping invalid example workflow %s: %s", path.name, exc)
        return out

    # ------------------------------------------------------------- samples
    def sample_paths(self) -> list[Path]:
        if not self.samples_dir.is_dir():
            return []
        return sorted(p for p in self.samples_dir.iterdir() if p.suffix.lower() in _IMAGE_SUFFIXES)

    def seed_samples(self, *, overwrite: bool = False) -> list[Path]:
        """Generate the synthetic samples with ``examples/generate_samples.py``."""
        script = self.examples_dir / "generate_samples.py"
        if not script.is_file():
            raise SamplesUnavailableError(f"sample generator not found at {script}")
        spec = importlib.util.spec_from_file_location("docflow_examples_generator", script)
        if spec is None or spec.loader is None:
            raise SamplesUnavailableError("cannot import the sample generator")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        paths = module.generate(self.samples_dir, overwrite=overwrite)
        logger.info("seeded %d sample image(s) into %s", len(paths), self.samples_dir)
        return paths

    def ensure_samples(self) -> None:
        if self.sample_paths():
            return
        try:
            self.seed_samples()
        except Exception as exc:  # never block start-up on optional demo data
            logger.warning("could not seed sample images: %s", exc)

    def catalog(self) -> ExampleCatalog:
        return ExampleCatalog(
            workflows=self.workflows(),
            sample_images=[
                SampleImage(filename=p.name, size_bytes=p.stat().st_size)
                for p in self.sample_paths()
            ],
        )

    def sample_batch(self) -> Batch:
        """Upload every sample image as a new batch (artifacts are de-duplicated by content)."""
        paths = self.sample_paths()
        if not paths:
            raise SamplesUnavailableError("No sample images found. Run `make seed-examples`.")
        return self.batches.create([UploadedFile(p.name, p.read_bytes()) for p in paths])
