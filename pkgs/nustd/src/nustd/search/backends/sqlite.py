"""SQLiteBackend: one SQLite file, an FTS5 table over the text beside a table of the docs' paths."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path as FilePath
from typing import TYPE_CHECKING

from .._base import (
    DEFAULT_LIMIT,
    ThreadedBackend,
    check_after,
    check_limit,
    check_text,
    dump_path,
    load_path,
    words,
)
from ..protocol import SearchHit, SearchPage


if TYPE_CHECKING:
    import os
    from collections.abc import Iterator, Sequence

    from ..protocol import Segment


__all__ = [
    "DEFAULT_BUSY_TIMEOUT",
    "DEFAULT_SNIPPET_TOKENS",
    "DEFAULT_SYNCHRONOUS",
    "SQLiteBackend",
]


DEFAULT_SYNCHRONOUS = "NORMAL"
"""``PRAGMA synchronous``: never corrupts the file, skips the fsync per commit."""

DEFAULT_BUSY_TIMEOUT = 60.0
"""Seconds a writer waits for its turn on the file before it gives up."""

DEFAULT_SNIPPET_TOKENS = 16
"""Words in a hit's snippet."""

# The marks SQLite puts around a matched word in a snippet, split out again
# into ``(text, matched)`` pieces. A put turns them into spaces, so no text
# carries one.
_OPEN = "\x02"
_CLOSE = "\x03"
_MARKS = str.maketrans({_OPEN: " ", _CLOSE: " "})

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS docs (
        id INTEGER PRIMARY KEY,
        logical TEXT NOT NULL UNIQUE,
        physical TEXT NOT NULL
    )
    """,
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS docs_text USING fts5(
        text,
        tokenize = 'unicode61 remove_diacritics 2',
        prefix = '2 3'
    )
    """,
)

# The ranked page: bm25 scores lower for a better hit, ties go by rowid. A
# page is taken by its place in that order, never by a score: bm25 hangs on
# the whole index, so a score kept from the page before means nothing after
# any put or drop.
_QUERY = """
    SELECT d.logical, d.physical, s.snip
    FROM (
        SELECT rowid, bm25(docs_text) AS score, snippet(docs_text, 0, ?, ?, '…', ?) AS snip
        FROM docs_text
        WHERE docs_text MATCH ?
    ) AS s
    JOIN docs AS d ON d.id = s.rowid
    ORDER BY s.score, s.rowid
    LIMIT ? OFFSET ?
"""


class SQLiteBackend(ThreadedBackend):
    """A full text index in one SQLite file, through FTS5.

    Two tables: ``docs`` gives each logical path a rowid and holds the
    physical path; ``docs_text``, an FTS5 table, holds the text under the
    same rowid. Paths are stored as compact JSON arrays, so ``1`` and
    ``"1"`` stay two segments.

    Args:
        path: the database file, made with its directory on first open. Its
            ``-wal`` and ``-shm`` companions sit next to it. Local disk only,
            never NFS.
        synchronous: ``PRAGMA synchronous``. ``"NORMAL"`` never corrupts
            the file, even on power loss, at the price of the last few
            commits before a power cut; ``"FULL"`` fsyncs every commit.
        busy_timeout: seconds a writer waits for its turn on the file before
            it raises ``sqlite3.OperationalError``.
        snippet_tokens: words in a hit's snippet, 1 to 64.

    Notes:
        - WAL mode: many processes open the same file and write it
          directly, taking turns on one file lock; readers never wait for a
          writer.
        - The tokenizer is ``unicode61`` with diacritics removed, so
          ``cafe`` finds ``café``. Prefix indexes on 2 and 3 letters keep a
          short word typed half way fast.
        - One connection per backend, used by one thread at a time. An
          async run waits its turn in a thread, never on the event loop.
        - A process opens its own backend: a fork must not inherit an open
          one.
    """

    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        synchronous: str = DEFAULT_SYNCHRONOUS,
        busy_timeout: float = DEFAULT_BUSY_TIMEOUT,
        snippet_tokens: int = DEFAULT_SNIPPET_TOKENS,
    ) -> None:
        if not 1 <= snippet_tokens <= 64:
            raise ValueError(f"snippet_tokens is 1 to 64, got {snippet_tokens}")
        self.path = FilePath(path)
        self._synchronous = synchronous
        self._busy_timeout = busy_timeout
        self._snippet_tokens = snippet_tokens
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None

    def open(self) -> None:
        """Open the file in WAL mode, making it and its tables when missing."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(self.path),
            timeout=self._busy_timeout,
            isolation_level=None,
            check_same_thread=False,
        )
        try:
            mode = conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
            if str(mode).lower() != "wal":
                raise RuntimeError(f"could not put {self.path} in WAL mode (got {mode!r})")
            conn.execute(f"PRAGMA synchronous = {self._synchronous}")
            conn.execute("BEGIN IMMEDIATE")
            for statement in _SCHEMA:
                conn.execute(statement)
            conn.execute("COMMIT")
        except BaseException:
            conn.close()
            raise
        self._conn = conn

    def close(self) -> None:
        """Close the file; closing a closed backend is a no-op."""
        with self._lock:
            conn, self._conn = self._conn, None
        if conn is not None:
            conn.close()

    @contextmanager
    def _held(self) -> Iterator[sqlite3.Connection]:
        """The connection, held by this thread alone."""
        with self._lock:
            if self._conn is None:
                raise RuntimeError(f"the search index at {self.path} is not open")
            yield self._conn

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        """The connection inside one write transaction, committed on success and rolled back on error."""
        with self._held() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def put(self, logical: Sequence[Segment], physical: Sequence[Segment], text: str) -> None:
        """Store the doc under ``logical``, replacing the one there; the same doc again changes nothing."""
        key, pointer = dump_path(logical), dump_path(physical)
        text = check_text(text).translate(_MARKS)
        with self._write() as conn:
            row = conn.execute("SELECT id, physical FROM docs WHERE logical = ?", (key,)).fetchone()
            if row is None:
                rowid = conn.execute(
                    "INSERT INTO docs (logical, physical) VALUES (?, ?)", (key, pointer)
                ).lastrowid
                conn.execute("INSERT INTO docs_text (rowid, text) VALUES (?, ?)", (rowid, text))
                return
            rowid, stored = row
            if stored != pointer:
                conn.execute("UPDATE docs SET physical = ? WHERE id = ?", (pointer, rowid))
            (old,) = conn.execute("SELECT text FROM docs_text WHERE rowid = ?", (rowid,)).fetchone()
            if old != text:
                conn.execute("UPDATE docs_text SET text = ? WHERE rowid = ?", (text, rowid))

    def drop(self, logical: Sequence[Segment]) -> bool:
        """Remove the doc under ``logical``; whether there was one."""
        key = dump_path(logical)
        with self._write() as conn:
            row = conn.execute("SELECT id FROM docs WHERE logical = ?", (key,)).fetchone()
            if row is None:
                return False
            conn.execute("DELETE FROM docs_text WHERE rowid = ?", row)
            conn.execute("DELETE FROM docs WHERE id = ?", row)
            return True

    def query(self, q: str, *, limit: int = DEFAULT_LIMIT, after: int | None = None) -> SearchPage:
        """A ranked page of the docs holding every word of ``q``, each as a prefix.

        Every word goes to FTS5 quoted, so nothing a person types reads as
        query syntax.
        """
        terms = words(q)
        limit, skip = check_limit(limit), check_after(after)
        if not terms:
            return SearchPage(())
        match = " ".join(f'"{term}"*' for term in terms)
        args = (_OPEN, _CLOSE, self._snippet_tokens, match, limit + 1, skip)
        with self._held() as conn:
            rows = conn.execute(_QUERY, args).fetchall()
        more = len(rows) > limit
        hits = tuple(
            SearchHit(load_path(logical), load_path(physical), _pieces(snip))
            for logical, physical, snip in rows[:limit]
        )
        return SearchPage(hits, skip + limit if more else None)


def _pieces(snippet: str) -> tuple[tuple[str, bool], ...]:
    """A marked snippet as ``(text, matched)`` pieces, empty ones left out."""
    pieces: list[tuple[str, bool]] = []
    first, *rest = snippet.split(_OPEN)
    if first:
        pieces.append((first, False))
    for chunk in rest:
        matched, _, plain = chunk.partition(_CLOSE)
        if matched:
            pieces.append((matched, True))
        if plain:
            pieces.append((plain, False))
    return tuple(pieces)
