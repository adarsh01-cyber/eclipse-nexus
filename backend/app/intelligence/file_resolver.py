"""File resolver — maps a document ``file_ref`` to a local file Path.

The existing ``documents.file_ref`` column stores references like
``s3://eclipse-synthetic/title_deed-PARC001.pdf``. The project does not
ship a MinIO client, so this resolver provides a deterministic local
mapping:

* ``s3://<bucket>/<key>``      →  ``<OCR_FIXTURES_DIR>/<key>``
* ``file:///abs/path``         →  ``/abs/path``
* bare relative path            →  ``<OCR_FIXTURES_DIR>/<path>``
* bare absolute path            →  used as-is

The resolver NEVER raises — it returns ``None`` when the file does not
exist or the scheme is unsupported. The OCR provider then produces a
deterministic "file unavailable" extraction result, and the service
optionally falls back to the deterministic MockOCRProvider.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

from app.intelligence.config import OCR_FIXTURES_DIR


def resolve_file_ref(file_ref: str, base_dir: Path | None = None) -> Path | None:
    """Resolve a document ``file_ref`` to a local Path.

    Returns the resolved Path if it exists on disk, otherwise None.
    Never raises — invalid refs and missing files both return None.
    """
    if not file_ref:
        return None

    base = base_dir if base_dir is not None else OCR_FIXTURES_DIR

    try:
        parsed = urlparse(file_ref)
    except ValueError:
        return None

    scheme = parsed.scheme.lower()

    if scheme in ("s3", "gs", "az"):
        # Object-storage ref: bucket is discarded, key is mapped under base_dir.
        key = parsed.path.lstrip("/")
        if not key:
            return None
        candidate = (base / key).resolve()
    elif scheme == "file":
        # file:// URL — path is already absolute.
        candidate = Path(parsed.path).resolve()
    elif scheme == "":
        # Bare path. If absolute, use as-is; otherwise treat as a key
        # under the fixtures dir.
        if os.path.isabs(file_ref):
            candidate = Path(file_ref).resolve()
        else:
            candidate = (base / file_ref).resolve()
    else:
        # Unknown scheme (http, ftp, etc.) — not supported locally.
        return None

    if candidate.exists() and candidate.is_file():
        return candidate
    return None


def read_bytes(file_ref: str, base_dir: Path | None = None) -> bytes | None:
    """Read up to ``max_bytes`` from the file referenced by ``file_ref``.

    Returns None if the file cannot be resolved or read.
    """
    path = resolve_file_ref(file_ref, base_dir=base_dir)
    if path is None:
        return None
    try:
        return path.read_bytes()
    except OSError:
        return None
