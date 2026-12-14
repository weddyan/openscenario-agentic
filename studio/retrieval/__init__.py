# SPDX-License-Identifier: MPL-2.0

"""Public retrieval and corpus indexing operations."""

from studio.retrieval.contracts import RetrievalBackend, RetrievalHit
from studio.retrieval.index import (
    backend,
    connect,
    indexed_document,
    ingest,
    search,
    tokens,
    upgrade_seed,
    vector,
    xml_reference,
)

__all__ = [
    "RetrievalBackend",
    "RetrievalHit",
    "backend",
    "connect",
    "indexed_document",
    "ingest",
    "search",
    "tokens",
    "upgrade_seed",
    "vector",
    "xml_reference",
]
