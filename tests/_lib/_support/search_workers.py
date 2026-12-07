"""Children for the ``nustd.search`` tests that run a backend in ``spawn``-ed processes.

A ``spawn`` child imports its target by module, so the targets live here, not
in the test files (pytest imports those by path).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.search import SQLiteBackend


if TYPE_CHECKING:
    from multiprocessing.queues import Queue
    from multiprocessing.synchronize import Barrier


__all__ = ["writer"]


def writer(path: str, me: int, count: int, barrier: Barrier, out: Queue) -> None:
    """Put ``count`` docs of its own and one shared doc, all at once with the other writer."""
    backend = SQLiteBackend(path)
    backend.open()
    try:
        barrier.wait()
        for i in range(count):
            backend.put(("w", me, i), ("w", me, i), f"writer{me} doc{i} shared words")
            backend.put(("shared",), ("shared", me), f"contested by writer{me}")
        out.put(me)
    finally:
        backend.close()
