"""Full text backends: plain Python indexes behind ``FtsBackend``, no Nu.

- ``SQLiteBackend``: one SQLite file, full text through FTS5 (stdlib ``sqlite3``).
"""

from __future__ import annotations

from .sqlite import SQLiteBackend


__all__ = ["SQLiteBackend"]
