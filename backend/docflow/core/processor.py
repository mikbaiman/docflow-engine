"""The plugin contract: every processing step is a :class:`BaseProcessor` subclass."""

from __future__ import annotations

import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Literal, TypeVar

from pydantic import BaseModel, ConfigDict

from docflow.core.ports import get_port_type


@dataclass(frozen=True)
class Port:
    """A named, typed input or output slot on a processor."""

    name: str
    type: str
    label: str | None = None
    description: str = ""
    optional: bool = False

    def __post_init__(self) -> None:
        get_port_type(self.type)  # fail fast on typos at import time


class EmptyConfig(BaseModel):
    """Config model for processors without tunable parameters."""

    model_config = ConfigDict(extra="forbid")


ConfigT = TypeVar("ConfigT", bound=BaseModel)

ExecutionMode = Literal["local", "interactive", "remote"]

_setup_lock = threading.Lock()


@dataclass
class ProcessContext:
    """Runtime information handed to :meth:`BaseProcessor.process`.

    ``source`` is set for the current batch item (source nodes read their data from it).
    ``work_dir`` is a scratch directory private to this node invocation.
    """

    run_id: str
    node_id: str
    item_id: str
    work_dir: Path
    source: SourceItem | None = None
    logger: logging.Logger = field(default_factory=lambda: logging.getLogger("docflow.plugin"))
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SourceItem:
    """A single entry of the uploaded batch (one input document image)."""

    item_id: str
    filename: str
    artifact_id: str
    path: Path


class BaseProcessor[ConfigT: BaseModel](ABC):
    """Abstract base class for all pipeline steps.

    Subclasses declare their metadata as class attributes and implement :meth:`process`::

        class Invert(BaseProcessor[EmptyConfig]):
            id = "invert"
            name = "Invert"
            category = "Filters"
            description = "Inverts pixel intensities."
            inputs = [Port("image", PortType.IMAGE_GRAYSCALE)]
            outputs = [Port("image", PortType.IMAGE_GRAYSCALE)]

            def process(self, inputs, config, context):
                return {"image": ImageOps.invert(inputs["image"])}

    The registry instantiates each processor **once** per process and reuses the instance,
    so expensive resources (e.g. ML models) can be loaded lazily in :meth:`setup` and kept
    on ``self``. ``process`` may be called from several worker threads at the same time.
    """

    id: ClassVar[str]
    name: ClassVar[str]
    category: ClassVar[str] = "General"
    description: ClassVar[str] = ""
    version: ClassVar[str] = "1.0.0"
    icon: ClassVar[str] = "box"  # any lucide.dev icon name
    inputs: ClassVar[list[Port]] = []
    outputs: ClassVar[list[Port]] = []
    config_model: ClassVar[type[BaseModel]] = EmptyConfig
    # Reserved for future phases (human-in-the-loop nodes, remote GPU workers).
    execution_mode: ClassVar[ExecutionMode] = "local"
    # Set to False for non-deterministic steps whose results must never be reused.
    cacheable: ClassVar[bool] = True

    _is_set_up: bool = False

    def setup(self) -> None:  # noqa: B027 - optional hook, intentionally empty
        """Load heavy resources. Called once, lazily, before the first ``process`` call."""

    def ensure_setup(self) -> None:
        if self._is_set_up:
            return
        with _setup_lock:
            if not self._is_set_up:
                self.setup()
                self._is_set_up = True

    @abstractmethod
    def process(
        self, inputs: dict[str, Any], config: ConfigT, context: ProcessContext
    ) -> dict[str, Any]:
        """Transform ``inputs`` (keyed by input port name) into outputs (keyed by output port)."""

    # ------------------------------------------------------------------ helpers
    @classmethod
    def input_port(cls, name: str) -> Port | None:
        return next((p for p in cls.inputs if p.name == name), None)

    @classmethod
    def output_port(cls, name: str) -> Port | None:
        return next((p for p in cls.outputs if p.name == name), None)

    @classmethod
    def parse_config(cls, raw: dict[str, Any] | None) -> BaseModel:
        return cls.config_model.model_validate(raw or {})

    @classmethod
    def config_schema(cls) -> dict[str, Any]:
        return cls.config_model.model_json_schema()
