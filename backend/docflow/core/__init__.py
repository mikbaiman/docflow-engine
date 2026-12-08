"""Public plugin API. Plugins should only need ``from docflow.core import ...``."""

from docflow.core.ports import PortType, PortTypeInfo, is_compatible, register_port_type
from docflow.core.processor import (
    BaseProcessor,
    EmptyConfig,
    Port,
    ProcessContext,
    SourceItem,
)
from docflow.core.registry import PluginRegistry

__all__ = [
    "BaseProcessor",
    "EmptyConfig",
    "PluginRegistry",
    "Port",
    "PortType",
    "PortTypeInfo",
    "ProcessContext",
    "SourceItem",
    "is_compatible",
    "register_port_type",
]
