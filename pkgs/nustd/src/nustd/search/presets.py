"""sqlite(): bind a backend under an index's name for the span of a tree."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.forms import Dict

from .backends import SQLiteBackend
from .backends.sqlite import DEFAULT_BUSY_TIMEOUT, DEFAULT_SNIPPET_TOKENS, DEFAULT_SYNCHRONOUS
from .fabric import SearchFabric
from .index import IndexName, index_name


if TYPE_CHECKING:
    import os

    from nu.lang import FloatArg, IntArg, StrArg

    from .index import IndexRef


__all__ = ["sqlite"]


def sqlite(
    index: IndexRef | StrArg,
    path: StrArg | os.PathLike[str],
    *,
    synchronous: StrArg = DEFAULT_SYNCHRONOUS,
    busy_timeout: FloatArg = DEFAULT_BUSY_TIMEOUT,
    snippet_tokens: IntArg = DEFAULT_SNIPPET_TOKENS,
) -> Provide:
    """Give an index one SQLite file at ``path``, full text through FTS5, open while the tree runs.

    Args:
        index: the index the backend binds under, its ``IndexRef`` or its name.
        path: the database file, made with its directory on first open.
            Local disk only, never NFS.
        synchronous: how hard a commit presses on the disk. ``"NORMAL"``
            never corrupts the file, even on power loss, and skips the fsync
            per commit; ``"FULL"`` fsyncs every commit.
        busy_timeout: seconds a writer waits for its turn on the file before
            giving up. Defaults to a minute, since writers are expected to
            queue.
        snippet_tokens: words in a hit's snippet, 1 to 64.

    Notes:
        - Every value may be a term, read when the bracket opens: a name that
          is no non-empty str raises ``TypeError`` then.
        - WAL mode, needing nothing outside the standard library: every
          process that binds the same path writes it directly, taking turns
          on one file lock, and readers never wait for a writer.

    Example:
        nu.With(nustd.search.sqlite(Notes, ".store/search.db"), body=Notes.query("groc"))
    """
    options = Dict.of(
        path=path,
        synchronous=synchronous,
        busy_timeout=busy_timeout,
        snippet_tokens=snippet_tokens,
    )
    return Provide(
        SearchFabric,
        kwargs={"backend": SQLiteBackend, "options": options},
        tag=IndexName(index_name(index)),
    )
