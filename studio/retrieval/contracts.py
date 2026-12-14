# SPDX-License-Identifier: MPL-2.0

"""Public contract for corpus retrieval plugins."""

from pathlib import Path
from typing import NotRequired, Protocol, TypedDict


class RetrievalHit(TypedDict):
    """Ranked corpus reference and optional generation context."""

    source: str
    path: str
    tags: NotRequired[str]
    xml: NotRequired[str]
    card: NotRequired[dict]
    profile: NotRequired[str]
    metadata: NotRequired[dict]
    xosc_template: NotRequired[str]


class RetrievalBackend(Protocol):
    """Interface implemented by pluggable corpus retrieval backends."""

    def ingest(self, root: Path, source: str) -> int:
        """Index a corpus and return the number of documents stored."""
        ...

    def search(self, prompt: str, limit: int) -> list[RetrievalHit]:
        """Return ranked references for the supplied brief."""
        ...
