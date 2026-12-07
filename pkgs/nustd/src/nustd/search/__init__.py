"""Nu search fabric: text under a path id, found by the words a person types, ranked a page at a time.

The fabric indexes and finds, nothing else. It knows nothing about where a
doc's text lives: a doc is ``(logical, physical, text)``, its two paths are
an id and a pointer for the caller, never read here.

Surface:
    - IndexRef(name): a named index; its terms are ``put``, ``drop`` and
      ``query``, and ``exists()`` asks whether a backend is bound.
    - sqlite(index, path): bind a backend under an index's name for the span
      of a tree.
    - SearchPut, SearchDrop, SearchQuery: the interactions those
      terms build; SearchFabric beneath them.
    - SearchBackend: the protocol every backend keeps, sync plus async twins.
    - SearchHit, SearchPage: what a query gives.
    - SQLiteBackend: the backend, plain Python, no Nu: what code outside a
      tree takes.

Example::

    Notes = nustd.search.IndexRef("notes")

    app = nu.With(
        nustd.search.sqlite(Notes, ".store/search.db"),
        body=nu.Seq(
            Notes.put(("notes", 3), ("notes", 3), "Groceries for the week"),
            Notes.query("groc"),
        ),
    )

The backends work without Nu too::

    backend = nustd.search.SQLiteBackend("/var/lib/app/search.db")
    backend.open()
    backend.put(("notes", 3), ("notes", 3), "Groceries for the week")
    page = backend.query("groc", limit=10)
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

from .backends import SQLiteBackend
from .protocol import Path, SearchBackend, SearchHit, SearchPage, Segment


if TYPE_CHECKING:
    from .fabric import SearchFabric
    from .index import IndexRef
    from .interactions import SearchDrop, SearchPut, SearchQuery
    from .presets import sqlite


# The Nu layer loads on first access, so the plain layers stay plain: a
# process that only drives a backend never imports Nu's engine.
_LAZY = {
    "IndexRef": "index",
    "SearchDrop": "interactions",
    "SearchFabric": "fabric",
    "SearchPut": "interactions",
    "SearchQuery": "interactions",
    "sqlite": "presets",
}


def __getattr__(name: str) -> object:
    """Load a Nu layer name on first access."""
    if name not in _LAZY:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(f".{_LAZY[name]}", __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted({*globals(), *_LAZY})


__all__ = [
    "IndexRef",
    "Path",
    "SQLiteBackend",
    "SearchBackend",
    "SearchDrop",
    "SearchFabric",
    "SearchHit",
    "SearchPage",
    "SearchPut",
    "SearchQuery",
    "Segment",
    "sqlite",
]
