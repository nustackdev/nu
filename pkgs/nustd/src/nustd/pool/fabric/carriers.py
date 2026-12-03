"""``CarrierBook``: a pool's in-process carrier records, beside its ``RunBook``.

A pool subclasses ``CarrierRecord`` with what its carrier needs (an asyncio
task, a thread's queue, a Ray actor) and keeps them in one ``CarrierBook``.
The book holds the fields every carrier has (handle, held, state, cause,
times, its runs' last errors), the live ones by id and the ended ones for
the last ``kept`` ends, and ends a carrier in one step: its record goes
``ended`` with its cause and its runs end on the ``RunBook`` (the started
one by the cause, the queued ones ``revoked``).

Which carrier runs what, and how it ends (a signal, a cancel, a forced actor
end), stays the pool's business.

Thread safe: one lock guards the books. A pool that keeps its own lock
around a carrier's fields may call in under it; the book never calls out
while holding its lock, but for the ``RunBook`` it ends runs on.
"""

from __future__ import annotations

import collections
import os
import socket
import threading
import time
from typing import TYPE_CHECKING, Generic, TypeVar

from .errors import UnknownHandle
from .handle import CarrierHandle
from .records import CarrierStatus, RunStatus


if TYPE_CHECKING:
    from collections.abc import Iterator

    from .book import RunBook
    from .handle import Handle


__all__ = ["CarrierBook", "CarrierRecord", "probe_owner"]


# How many of its runs' last errors a carrier keeps for its status.
_ERRORS = 16


class CarrierRecord:
    """The fields every pool keeps on one carrier. A pool subclasses it with its own.

    Attributes:
        handle: its carrier handle.
        held: launched and held (True), or placed by the pool for its own runs.
        state: ``pending``, ``running``, ``stopping`` or ``ended``.
        cause: why it ended, once ended.
        started_at: wall clock time it came up.
        ended_at: wall clock time it ended.
        errors: its runs' last ``(run id, error)`` pairs, oldest first.
    """

    __slots__ = ("cause", "ended_at", "errors", "handle", "held", "started_at", "state")

    def __init__(self, handle: CarrierHandle, *, held: bool) -> None:
        self.handle = handle
        self.held = held
        self.state = "pending"
        self.cause: str | None = None
        self.started_at: float | None = None
        self.ended_at: float | None = None
        self.errors: collections.deque[tuple[str, BaseException]] = collections.deque(
            maxlen=_ERRORS
        )

    @property
    def id(self) -> str:
        """The carrier's id."""
        return str(self.handle["carrier"])

    def status(self, runs: RunBook, exitcode: int | None = None) -> CarrierStatus:
        """The record as a ``CarrierStatus``, with its run and queued runs read off ``runs``."""
        run, queued = runs.carrier_view(self.handle)
        return CarrierStatus(
            handle=self.handle.copy(),
            state=self.state,
            cause=self.cause if self.state == "ended" else None,
            exitcode=exitcode,
            run=run,
            queued=queued,
            errors=tuple(self.errors),
            started_at=self.started_at,
            ended_at=self.ended_at,
        )


C = TypeVar("C", bound=CarrierRecord)


class CarrierBook(Generic[C]):
    """Carrier records for one pool instance, live and recently ended.

    Args:
        runs: the pool's ``RunBook``; a carrier's end ends its runs there.
        kept: how many ended records stay readable.
    """

    def __init__(self, runs: RunBook, kept: int = 1024) -> None:
        self._runs = runs
        self._lock = threading.Lock()
        self._live: dict[str, C] = {}
        self._ended: collections.OrderedDict[str, C] = collections.OrderedDict()
        self._kept = kept

    def add(self, record: C) -> C:
        """Put a new carrier on the books, live."""
        with self._lock:
            self._live[record.id] = record
        return record

    def get(self, cid: str) -> C | None:
        """The live record of carrier ``cid``, or None."""
        with self._lock:
            return self._live.get(cid)

    def find(self, cid: str) -> C | None:
        """The record of carrier ``cid``, live or ended, or None."""
        with self._lock:
            return self._live.get(cid) or self._ended.get(cid)

    def live(self) -> list[C]:
        """Every live record, in the order they were added."""
        with self._lock:
            return list(self._live.values())

    def held(self) -> list[C]:
        """The live held records, in the order they were added."""
        return [record for record in self.live() if record.held]

    def __iter__(self) -> Iterator[C]:
        return iter(self.live())

    def end(
        self,
        record: C,
        cause: str,
        *,
        runs_by: str | None = None,
        error: BaseException | None = None,
    ) -> list[RunStatus] | None:
        """End a carrier once: ``ended`` with ``cause``, off the live books, its runs ended.

        Args:
            record: the carrier.
            cause: why it ended.
            runs_by: the cause its started run ends by, when not ``cause``
                (a stop that had to force the end ends its run ``stopped``).
            error: kept on its started run's status.

        Returns:
            The ended runs' statuses, or None when it had ended already.
        """
        with self._lock:
            if record.state == "ended":
                return None
            record.state = "ended"
            record.cause = cause
            record.ended_at = time.time()
            self._live.pop(record.id, None)
            self._ended[record.id] = record
            while len(self._ended) > self._kept:
                self._ended.popitem(last=False)
        return self._runs.end_carrier(record.handle, cause=runs_by or cause, error=error)


def probe_owner(handle: Handle) -> RunStatus | CarrierStatus:
    """What can be said of an in-process carrier (a thread, an asyncio task) from outside its pool.

    It lives in its owner's process. When that process is gone (same host,
    ``owner_pid`` no longer exists) a run ended ``lost`` and a carrier ended
    with cause ``parent_died``. While it lives, or on another host, only the
    owning pool knows.

    Raises:
        UnknownHandle: the owner may still be alive; ask its pool.
    """
    pid = handle.get("owner_pid")
    if handle.get("host") == socket.gethostname() and isinstance(pid, int) and not _alive(pid):
        if isinstance(handle, CarrierHandle):
            return CarrierStatus(handle=handle.copy(), state="ended", cause="parent_died")
        return RunStatus(handle=handle.copy(), state="ended", exit="lost")  # type: ignore[arg-type]
    msg = f"{handle.id} is owned by a live {handle.kind} pool elsewhere; only it knows the state"
    raise UnknownHandle(msg)


def _alive(pid: int) -> bool:
    if pid <= 0:
        return True  # cannot tell: assume alive
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
