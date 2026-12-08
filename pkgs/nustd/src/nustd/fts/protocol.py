"""What a full text backend is: text under an id, found by words, ranked a page at a time."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


__all__ = ["FtsBackend", "FtsHit", "FtsPage"]


@dataclass(frozen=True)
class FtsHit:
    """One doc a query found.

    ``id`` and ``data`` are the doc's, as put. ``snippet`` is the best stretch
    of the doc's text for the query, as pieces that join back to it:
    ``(text, matched)``, where ``matched`` marks a piece the query hit. A hit
    carries no score: its place on the page is its rank.
    """

    id: bytes
    data: bytes
    snippet: tuple[tuple[str, bool], ...]

    def to_dict(self) -> dict[str, object]:
        """Plain dict, for a term's value or the wire."""
        return {"id": self.id, "data": self.data, "snippet": self.snippet}


@dataclass(frozen=True)
class FtsPage:
    """A ranked page of hits, and where the next page starts.

    ``cursor`` is the next page's place in the ranking: the count of hits
    ranked before it, an ``int``. None on the last page.
    """

    hits: tuple[FtsHit, ...]
    cursor: int | None = None

    def to_dict(self) -> dict[str, object]:
        """Plain dict, for a term's value or the wire."""
        return {"hits": [hit.to_dict() for hit in self.hits], "cursor": self.cursor}


@runtime_checkable
class FtsBackend(Protocol):
    """Text under an id: put, drop, and a ranked query a page at a time.

    A doc is ``(id, text, data)``. ``id`` is its key, one doc per id.
    ``data`` is whatever the caller wants back with every hit; the backend
    never reads it. Both are ``bytes``: what they encode is the caller's.

    Every call is idempotent: a put of the doc already there, or a drop of
    a doc that is not, changes nothing.

    A query is the words a person typed, never a query language: every word
    in it must appear in a doc, and each word matches as a prefix, so a
    query typed half way already finds. Punctuation only splits words.

    Pages are taken by place in the ranking, not by score: ``after`` is the
    count of hits a page skips. Ranks hang on the whole index, so a put or
    a drop between two pages shifts them and a page may repeat a hit or
    miss one. A caller that drops hits it has paged past lowers its next
    ``after`` by as many.
    """

    def open(self) -> None:
        """Open the index.

        Every other call needs it open.
        """
        ...

    def close(self) -> None:
        """Close the index."""
        ...

    def put(self, id: bytes, text: str, data: bytes = b"") -> None:
        """Store the doc under ``id``, replacing the one there."""
        ...

    def drop(self, id: bytes) -> bool:
        """Remove the doc under ``id``; whether there was one."""
        ...

    def query(self, q: str, *, limit: int = 20, after: int = 0) -> FtsPage:
        """A ranked page of the docs holding every word of ``q``.

        Args:
            q: the words to find. No word in it, an empty page.
            limit: the most hits on the page, 1 or more.
            after: the page's place in the ranking, the ``cursor`` of the
                page before; 0 for the first page.
        """
        ...

    async def aput(self, id: bytes, text: str, data: bytes = b"") -> None:
        """``put``, off the event loop."""
        ...

    async def adrop(self, id: bytes) -> bool:
        """``drop``, off the event loop."""
        ...

    async def aquery(self, q: str, *, limit: int = 20, after: int = 0) -> FtsPage:
        """``query``, off the event loop."""
        ...
