"""Nu full text search fabric: text under an id, found by the words a person types, ranked a page at a time.

The fabric indexes and finds, nothing else. It knows nothing about where a
doc's text lives: a doc is ``(id, text, data)``, its id and data are bytes
for the caller, never read here.

Surface:
    - IndexRef(name): a named index; its terms are ``put``, ``drop`` and
      ``query``, and ``exists()`` asks whether a backend is bound.
    - sqlite(index, path): bind a backend under an index's name for the span
      of a tree.
    - FtsPut, FtsDrop, FtsQuery: the interactions those terms build;
      FtsFabric beneath them.
    - FtsBackend: the protocol every backend keeps, sync plus async twins.
    - FtsHit, FtsPage: what a query gives.
    - SQLiteBackend: the backend, plain Python, no Nu: what code outside a
      tree takes.

Example::

    Notes = nustd.fts.IndexRef("notes")

    app = nu.With(
        nustd.fts.sqlite(Notes, ".store/notes.db"),
        body=nu.Seq(
            Notes.put(b"note-3", "Groceries for the week"),
            Notes.query("groc"),
        ),
    )

The backends work without Nu too::

    backend = nustd.fts.SQLiteBackend("/var/lib/app/notes.db")
    backend.open()
    backend.put(b"note-3", "Groceries for the week")
    page = backend.query("groc", limit=10)
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING

from .backends import SQLiteBackend
from .protocol import FtsBackend, FtsHit, FtsPage


if TYPE_CHECKING:
    from .fabric import FtsFabric
    from .index import IndexRef
    from .interactions import FtsDrop, FtsPut, FtsQuery
    from .presets import sqlite


# The Nu layer loads on first access, so the plain layers stay plain: a
# process that only drives a backend never imports Nu's engine.
_LAZY = {
    "FtsDrop": "interactions",
    "FtsFabric": "fabric",
    "FtsPut": "interactions",
    "FtsQuery": "interactions",
    "IndexRef": "index",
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
    "FtsBackend",
    "FtsDrop",
    "FtsFabric",
    "FtsHit",
    "FtsPage",
    "FtsPut",
    "FtsQuery",
    "IndexRef",
    "SQLiteBackend",
    "sqlite",
]
