"""Filesystem implementation of :class:`ArtifactStore`.

Layout under ``root``::

    artifacts/ab/abcdef....png        immutable blobs, named by SHA-256 of their content
    artifacts/ab/abcdef....meta.json  port type + media type
    cache/<key>.json                  step cache: {output port -> artifact ref}
    documents/<namespace>/<id>.json   batches, runs
    scratch/...                       per-node temporary working directories
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from docflow.schemas.run import ArtifactRef
from docflow.storage.base import ArtifactNotFoundError, ArtifactStore

_ID_RE = re.compile(r"^[a-f0-9]{16,64}$")
_SAFE_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class LocalArtifactStore(ArtifactStore):
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        for sub in ("artifacts", "cache", "documents", "scratch"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------- blobs
    def _blob_dir(self, artifact_id: str) -> Path:
        if not _ID_RE.match(artifact_id):
            raise ArtifactNotFoundError(artifact_id)
        return self.root / "artifacts" / artifact_id[:2]

    def _meta_path(self, artifact_id: str) -> Path:
        return self._blob_dir(artifact_id) / f"{artifact_id}.meta.json"

    def put_bytes(
        self, data: bytes, *, port_type: str, media_type: str, extension: str
    ) -> ArtifactRef:
        artifact_id = hashlib.sha256(data).hexdigest()[:40]
        ref = ArtifactRef(id=artifact_id, port_type=port_type, media_type=media_type)
        meta_path = self._meta_path(artifact_id)
        if not meta_path.exists():
            _atomic_write(self._blob_dir(artifact_id) / f"{artifact_id}.{extension}", data)
            meta = {**ref.model_dump(), "extension": extension, "size": len(data)}
            _atomic_write(meta_path, json.dumps(meta).encode())
        return ref

    def _meta(self, artifact_id: str) -> dict:
        try:
            return json.loads(self._meta_path(artifact_id).read_text())
        except FileNotFoundError:
            raise ArtifactNotFoundError(artifact_id) from None

    def get_ref(self, artifact_id: str) -> ArtifactRef:
        return ArtifactRef.model_validate(
            {k: v for k, v in self._meta(artifact_id).items() if k in ArtifactRef.model_fields}
        )

    def local_path(self, artifact_id: str) -> Path:
        meta = self._meta(artifact_id)
        return self._blob_dir(artifact_id) / f"{artifact_id}.{meta['extension']}"

    def get_bytes(self, artifact_id: str) -> bytes:
        return self.local_path(artifact_id).read_bytes()

    def exists(self, artifact_id: str) -> bool:
        try:
            return self.local_path(artifact_id).exists()
        except ArtifactNotFoundError:
            return False

    # ------------------------------------------------------------- step cache
    def cache_get(self, key: str) -> dict[str, ArtifactRef] | None:
        path = self.root / "cache" / f"{key}.json"
        try:
            raw = json.loads(path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return None
        outputs = {port: ArtifactRef.model_validate(ref) for port, ref in raw.items()}
        if not all(self.exists(ref.id) for ref in outputs.values()):
            return None
        return outputs

    def cache_put(self, key: str, outputs: dict[str, ArtifactRef]) -> None:
        payload = {port: ref.model_dump() for port, ref in outputs.items()}
        _atomic_write(self.root / "cache" / f"{key}.json", json.dumps(payload).encode())

    # ------------------------------------------------------------- documents
    def _doc_path(self, namespace: str, doc_id: str) -> Path:
        if not (_SAFE_RE.match(namespace) and _SAFE_RE.match(doc_id)):
            raise ValueError("invalid document path")
        return self.root / "documents" / namespace / f"{doc_id}.json"

    def save_document(self, namespace: str, doc_id: str, payload: str) -> None:
        _atomic_write(self._doc_path(namespace, doc_id), payload.encode())

    def load_document(self, namespace: str, doc_id: str) -> str | None:
        try:
            return self._doc_path(namespace, doc_id).read_text()
        except (FileNotFoundError, ValueError):
            return None

    def scratch_dir(self, *parts: str) -> Path:
        if not all(_SAFE_RE.match(p) for p in parts):
            raise ValueError("invalid scratch path")
        path = self.root.joinpath("scratch", *parts)
        path.mkdir(parents=True, exist_ok=True)
        return path
