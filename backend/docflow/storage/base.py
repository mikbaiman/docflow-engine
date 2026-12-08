"""Storage abstraction. The engine only talks to :class:`ArtifactStore`, so a future
S3/MinIO implementation (e.g. for remote GPU workers) is a drop-in replacement."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from docflow.core.ports import get_port_type
from docflow.schemas.run import ArtifactRef


class ArtifactNotFoundError(KeyError):
    pass


class ArtifactStore(ABC):
    """Content-addressed, immutable blob store plus a small step-output cache index."""

    # ------------------------------------------------------------- blobs
    @abstractmethod
    def put_bytes(
        self, data: bytes, *, port_type: str, media_type: str, extension: str
    ) -> ArtifactRef: ...

    @abstractmethod
    def get_bytes(self, artifact_id: str) -> bytes: ...

    @abstractmethod
    def get_ref(self, artifact_id: str) -> ArtifactRef: ...

    @abstractmethod
    def local_path(self, artifact_id: str) -> Path: ...

    @abstractmethod
    def exists(self, artifact_id: str) -> bool: ...

    def put_value(self, value: Any, port_type: str) -> ArtifactRef:
        codec = get_port_type(port_type).codec
        return self.put_bytes(
            codec.encode(value),
            port_type=port_type,
            media_type=codec.media_type,
            extension=codec.extension,
        )

    def get_value(self, artifact_id: str) -> Any:
        ref = self.get_ref(artifact_id)
        return get_port_type(ref.port_type).codec.decode(self.get_bytes(artifact_id))

    # ------------------------------------------------------------- step cache
    @abstractmethod
    def cache_get(self, key: str) -> dict[str, ArtifactRef] | None: ...

    @abstractmethod
    def cache_put(self, key: str, outputs: dict[str, ArtifactRef]) -> None: ...

    # ------------------------------------------------------------- documents
    @abstractmethod
    def save_document(self, namespace: str, doc_id: str, payload: str) -> None: ...

    @abstractmethod
    def load_document(self, namespace: str, doc_id: str) -> str | None: ...

    @abstractmethod
    def scratch_dir(self, *parts: str) -> Path: ...
