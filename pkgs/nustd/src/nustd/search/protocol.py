"""What a search backend is: text under a path id, found by words, ranked a page at a time."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, Union, runtime_checkable


if TYPE_CHECKING:
    from collections.abc import Sequence


__all__ = [
    "Path",
    "SearchBackend",
    "SearchHit",
    "SearchPage",
    "Segment",
]


Segment = Union[str, int]  # noqa: UP007
"""One step of a path: a ``str`` or an ``int``, never a ``bool``."""

Path = tuple[Segment, ...]
"""A path: one or more segments, such as ``("notes", 3, "title")``."""


@dataclass(frozen=True)
class SearchHit:
    """One doc a query found.

    ``snippet`` is the best stretch of the doc's text for the query, as
    pieces that join back to it: ``(text, matched)``, where ``matched`` marks
    a piece the query hit. A hit carries no score: its place on the page is
    its rank.
    """

    logical: Path
    physical: Path
    snippet: tuple[tuple[str, bool], ...]

    def to_dict(self) -> dict[str, object]:
        """Plain dict, for a term's value or the wire."""
        return {
            "logical": self.logical,
            "physical": self.physical,
            "snippet": self.snippet,
        }


@dataclass(frozen=True)
class SearchPage:
    """A ranked page of hits, and where the next page starts.

    ``cursor`` is the next page's place in the ranking: the count of hits
    ranked before it, an ``int``. None on the last page.
    """

    hits: tuple[SearchHit, ...]
    cursor: int | None = None

    def to_dict(self) -> dict[str, object]:
        """Plain dict, for a term's value or the wire."""
        return {"hits": [hit.to_dict() for hit in self.hits], "cursor": self.cursor}


@runtime_checkable
class SearchBackend(Protocol):
    """Text under a path id: put, drop, and a ranked query a page at a time.

    A doc is ``(logical, physical, text)``. ``logical`` is the doc's id, one
    doc per id. ``physical`` is a second path the doc carries and gives back
    with every hit, a pointer for the caller; the backend never reads it.
    Paths are tuples of ``str`` and ``int`` segments.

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

    def put(self, logical: Sequence[Segment], physical: Sequence[Segment], text: str) -> None:
        """Store the doc under ``logical``, replacing the one there."""
        ...

    def drop(self, logical: Sequence[Segment]) -> bool:
        """Remove the doc under ``logical``; whether there was one."""
        ...

    def query(self, q: str, *, limit: int = 20, after: int | None = None) -> SearchPage:
        """A ranked page of the docs holding every word of ``q``.

        Args:
            q: the words to find. No word in it, an empty page.
            limit: the most hits on the page, 1 or more.
            after: the page's place in the ranking, the ``cursor`` of the
                page before; None or 0 for the first page.
        """
        ...

    async def aput(
        self, logical: Sequence[Segment], physical: Sequence[Segment], text: str
    ) -> None:
        """``put``, off the event loop."""
        ...

    async def adrop(self, logical: Sequence[Segment]) -> bool:
        """``drop``, off the event loop."""
        ...

    async def aquery(self, q: str, *, limit: int = 20, after: int | None = None) -> SearchPage:
        """``query``, off the event loop."""
        ...
