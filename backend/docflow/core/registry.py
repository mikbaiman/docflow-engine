"""Auto-discovery of processors from plugin directories.

Every ``*.py`` file and every package (directory with ``__init__.py``) inside a plugin
directory is imported; each concrete :class:`BaseProcessor` subclass found in it is
registered under its ``id``. A plugin that fails to import (missing dependency, syntax
error...) is reported in :attr:`PluginRegistry.errors` instead of crashing the server.
"""

from __future__ import annotations

import importlib.util
import inspect
import logging
import sys
import threading
import traceback
import types
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from docflow.core.ports import all_port_types
from docflow.core.processor import BaseProcessor
from docflow.schemas.plugin import (
    PluginCatalog,
    PluginLoadError,
    PluginManifest,
    PortSchema,
    PortTypeSchema,
)

logger = logging.getLogger(__name__)

_NAMESPACE = "docflow_plugins"


class PluginError(Exception):
    pass


class PluginRegistry:
    def __init__(self, plugin_dirs: Iterable[Path] = ()) -> None:
        self.plugin_dirs = [Path(d) for d in plugin_dirs]
        self._processors: dict[str, BaseProcessor] = {}
        self._sources: dict[str, str] = {}
        self.errors: list[PluginLoadError] = []
        self._lock = threading.RLock()
        self._generation = 0

    # ------------------------------------------------------------ discovery
    def discover(self) -> PluginRegistry:
        """(Re)load every plugin directory. Safe to call at runtime to pick up new plugins."""
        with self._lock:
            self._generation += 1
            self._processors.clear()
            self._sources.clear()
            self.errors = []
            for directory in self.plugin_dirs:
                if not directory.is_dir():
                    logger.warning("plugin directory %s does not exist", directory)
                    continue
                for entry in sorted(directory.iterdir()):
                    if entry.name.startswith(("_", ".")):
                        continue
                    if entry.is_file() and entry.suffix == ".py":
                        self._load(entry, entry)
                    elif entry.is_dir() and (entry / "__init__.py").is_file():
                        self._load(entry / "__init__.py", entry)
            logger.info(
                "registered %d processor(s): %s", len(self._processors), sorted(self._processors)
            )
        return self

    def _load(self, file: Path, source: Path) -> None:
        if _NAMESPACE not in sys.modules:
            ns = types.ModuleType(_NAMESPACE)
            ns.__path__ = []
            sys.modules[_NAMESPACE] = ns
        module_name = f"{_NAMESPACE}.g{self._generation}_{source.stem}"
        is_package = file.name == "__init__.py"
        try:
            spec = importlib.util.spec_from_file_location(
                module_name,
                file,
                submodule_search_locations=[str(source)] if is_package else None,
            )
            if spec is None or spec.loader is None:
                raise PluginError("cannot create import spec")
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            found = [
                obj
                for obj in vars(module).values()
                if inspect.isclass(obj)
                and issubclass(obj, BaseProcessor)
                and not inspect.isabstract(obj)
                and obj.__module__.startswith(module_name)
            ]
            if not found:
                raise PluginError("no BaseProcessor subclass found")
            for cls in found:
                self.register(cls, source=str(source.name))
        except Exception as exc:
            sys.modules.pop(module_name, None)
            logger.error("failed to load plugin %s: %s", source, exc)
            logger.debug("%s", traceback.format_exc())
            self.errors.append(
                PluginLoadError(source=source.name, error=f"{type(exc).__name__}: {exc}")
            )

    def register(self, cls: type[BaseProcessor], *, source: str = "<code>") -> None:
        _validate_processor_class(cls)
        with self._lock:
            if cls.id in self._processors:
                raise PluginError(
                    f"duplicate processor id {cls.id!r} ({source} and {self._sources[cls.id]})"
                )
            self._processors[cls.id] = cls()
            self._sources[cls.id] = source

    # ------------------------------------------------------------ lookup
    def get(self, plugin_id: str) -> BaseProcessor:
        try:
            return self._processors[plugin_id]
        except KeyError:
            raise KeyError(f"unknown plugin {plugin_id!r}") from None

    def __contains__(self, plugin_id: object) -> bool:
        return plugin_id in self._processors

    def ids(self) -> list[str]:
        return sorted(self._processors)

    # ------------------------------------------------------------ manifests
    def manifest(self, plugin_id: str) -> PluginManifest:
        proc = self.get(plugin_id)
        return PluginManifest(
            id=proc.id,
            name=proc.name,
            category=proc.category,
            description=proc.description,
            version=proc.version,
            icon=proc.icon,
            inputs=[_port_schema(p) for p in proc.inputs],
            outputs=[_port_schema(p) for p in proc.outputs],
            config_schema=proc.config_schema(),
            execution_mode=proc.execution_mode,
            interactive=proc.interactive,
            interaction_kind=proc.interaction_kind or None,
            provides_batch=proc.provides_batch,
            source=self._sources[plugin_id],
        )

    def catalog(self) -> PluginCatalog:
        with self._lock:
            plugins = [self.manifest(pid) for pid in self.ids()]
            errors = list(self.errors)
        port_types = [
            PortTypeSchema(
                id=t.id,
                label=t.label,
                color=t.color,
                description=t.description,
                parent=t.parent,
                media_type=t.codec.media_type,
                previewable=t.previewable,
            )
            for t in all_port_types()
        ]
        return PluginCatalog(plugins=plugins, port_types=port_types, errors=errors)


def _port_schema(port) -> PortSchema:
    return PortSchema(
        name=port.name,
        type=port.type,
        label=port.label or port.name.replace("_", " ").title(),
        description=port.description,
        optional=port.optional,
    )


def _validate_processor_class(cls: type[BaseProcessor]) -> None:
    for attr in ("id", "name"):
        if not isinstance(getattr(cls, attr, None), str) or not getattr(cls, attr):
            raise PluginError(f"{cls.__name__} must define a non-empty string `{attr}`")
    if not (inspect.isclass(cls.config_model) and issubclass(cls.config_model, BaseModel)):
        raise PluginError(f"{cls.__name__}.config_model must be a pydantic BaseModel subclass")
    for kind, ports in (("input", cls.inputs), ("output", cls.outputs)):
        names = [p.name for p in ports]
        if len(names) != len(set(names)):
            raise PluginError(f"{cls.__name__} has duplicate {kind} port names")
    if not cls.outputs:
        raise PluginError(f"{cls.__name__} must declare at least one output port")
    if cls.interactive:
        if not cls.interaction_kind or not cls.editor_ports or not cls.response_ports:
            raise PluginError(
                f"{cls.__name__} is interactive: set interaction_kind, editor_ports and "
                "response_ports"
            )
        if cls.cacheable:
            raise PluginError(f"{cls.__name__}: interactive processors must set cacheable=False")
    if cls.provides_batch and cls.inputs:
        raise PluginError(f"{cls.__name__}: batch providers are source nodes (no inputs)")
