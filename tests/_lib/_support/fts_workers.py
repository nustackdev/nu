"""Children for the ``nustd.fts`` tests that run a backend in ``spawn``-ed processes.

A ``spawn`` child imports its target by module, so the targets live here, not
in the test files (pytest imports those by path).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.fts import SQLiteBackend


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
            backend.put(f"w{me}-{i}".encode(), f"writer{me} doc{i} shared words")
            backend.put(b"shared", f"contested by writer{me}", str(me).encode())
        out.put(me)
    finally:
        backend.close()
