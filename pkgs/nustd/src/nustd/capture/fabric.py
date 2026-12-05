"""Output, the buffer a capture fills, and the router that fills it.

The OS gives a process one stdout and one stderr, shared by all its threads
and tasks, and Python's redirects swap them for the whole process. To tell
apart what bodies running side by side in one process write, a router is put
on ``sys.stdout`` and ``sys.stderr`` once, and stays. On each write it looks
at a contextvar, which follows the asyncio task (and every task it starts),
and a thread started with the context copied (``asyncio.to_thread``, nu's own
pools): set, the write goes to that capture's :class:`Output`; unset, through
to the stream the router was put over. The way Jupyter's kernel sends a
thread's prints to the cell that started it.

What no router can see: a thread started without the context (a plain
``threading.Thread``, a library's own pool), C code or a subprocess writing
to file descriptor 1 or 2, and a handle to the stream taken before the router
went on (a ``logging.StreamHandler`` made earlier holds the old
``sys.stderr``). Those reach the process's streams as before.
"""

from __future__ import annotations

import contextvars
import sys
import threading
import time
from collections import deque

from nu.context import Fabric


__all__ = ["STDERR", "STDOUT", "Output", "current", "install"]


#: The stream names an entry carries.
STDOUT = "stdout"
STDERR = "stderr"

#: The capture this task or thread writes to, None outside one.
current: contextvars.ContextVar[Output | None] = contextvars.ContextVar(
    "nustd_capture", default=None
)

_INSTALL = threading.Lock()


class Output(Fabric):
    """What a capture caught and nobody has taken yet, a line per entry. Thread safe.

    Args:
        cap: the most entries held; past it the oldest drop. None holds all.

    Notes:
        - An entry is ``[ts, stream, text]``: the time the line came in, the
          stream (``"stdout"`` or ``"stderr"``) and the line without its
          newline. One list for both streams keeps them in the order they
          were written.
        - A write without a newline waits for the rest of its line, or for a
          final take.
    """

    def __init__(self, cap: int | None = None) -> None:
        self._lock = threading.Lock()
        self._lines: deque[list] = deque(maxlen=cap)
        self._partial: dict[str, str] = {}

    def write(self, stream: str, text: str) -> None:
        """Add ``text`` written to ``stream``, cut into lines."""
        with self._lock:
            *lines, rest = (self._partial.pop(stream, "") + text).split("\n")
            now = time.time()
            self._lines.extend([now, stream, line] for line in lines)
            if rest:
                self._partial[stream] = rest

    @property
    def pending(self) -> bool:
        """Whether a whole line came in since the last take."""
        with self._lock:
            return bool(self._lines)

    def take(self, *, final: bool = False) -> list[list]:
        """The entries not taken yet, oldest first, and forget them. With ``final``, unfinished lines too."""
        with self._lock:
            if final:
                now = time.time()
                self._lines.extend([now, s, t] for s, t in self._partial.items())
                self._partial.clear()
            taken = list(self._lines)
            self._lines.clear()
            return taken


class _Router:
    """Stands in for ``sys.stdout`` or ``sys.stderr``: each write to the current capture, else through."""

    def __init__(self, stream: str, through: object) -> None:
        self._stream = stream
        self._through = through

    def write(self, text: str) -> int:
        out = current.get()
        if out is None:
            return int(self._through.write(text))  # type: ignore[attr-defined]
        out.write(self._stream, text)
        return len(text)

    def flush(self) -> None:
        if current.get() is None:
            self._through.flush()  # type: ignore[attr-defined]

    def __getattr__(self, name: str) -> object:
        return getattr(self._through, name)


def install() -> None:
    """Put the router on ``sys.stdout`` and ``sys.stderr``, unless it is already there."""
    with _INSTALL:
        if not isinstance(sys.stdout, _Router):
            sys.stdout = _Router(STDOUT, sys.stdout)  # type: ignore[assignment]
        if not isinstance(sys.stderr, _Router):
            sys.stderr = _Router(STDERR, sys.stderr)  # type: ignore[assignment]
