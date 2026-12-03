"""``RunBook``: a pool's in-process run records, with both queues, exit waits and bounded history.

Every pool keeps one. A record goes ``pending`` -> ``running`` ->
(``stopping``) -> ``ended``; verbs asked on the way are kept (the strongest
wins), and ``end`` decides the exit by the protocol rule
(``records.exit_of``). Ended records stay readable for the last ``kept``
ends, then ``status`` raises ``UnknownHandle``.

A pending run waits in one of two places, named on its record:

- ``"pool"``: the pool queue. A run the pool places itself waits here while
  the pool is at its ``limit``.
- ``"carrier"``: a held carrier's queue. A run sent to a held carrier while
  it is busy waits on that carrier.

The book keeps the order runs were added in, so ``queued(...)`` is FIFO for
either queue, and it answers per carrier (by the run handle's ``carrier``
key): ``current`` (the run on it now), ``queued`` (the runs waiting on it),
``carrier_view`` (both, for a ``CarrierStatus``). When a carrier ends,
``end_carrier`` ends its runs in one step: the running one by the carrier's
cause, the queued ones ``revoked``.

The book holds records, not policy: which run a pool starts next, and on
which carrier, is the pool's business. ``data`` on a record is the pool's
own per-run slot (a job token, an asyncio task, a queue item).

Thread safe: one lock guards the books. ``wait`` blocks a thread on the
record's event; ``await_`` waits on the running loop for a future the end
resolves through that loop, so no thread is held.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import itertools
import threading
import time
from typing import TYPE_CHECKING

from .errors import UnknownHandle
from .records import RunStatus, exit_of, stronger
from .signal import RunSignal


if TYPE_CHECKING:
    from collections.abc import Mapping

    from .handle import RunHandle


__all__ = ["QUEUES", "RunBook", "RunRecord"]


# Where a pending run waits.
QUEUES = ("pool", "carrier")

_seq = itertools.count()


class RunRecord:
    """One run's live record. Read it through ``RunBook``; fields change under its lock.

    Attributes:
        handle: the run handle.
        state: ``pending``, ``running``, ``stopping`` or ``ended``.
        queue: where a pending run waits (``"pool"``, ``"carrier"``), None
            once it started (or when the pool does not say).
        asked: the strongest verb asked so far.
        signal: the run's ``RunSignal``; bind it in the run's frame.
        data: the pool's own per-run slot.
    """

    __slots__ = (
        "asked",
        "data",
        "done",
        "ended_at",
        "error",
        "exit",
        "handle",
        "interrupted_at",
        "queue",
        "seq",
        "signal",
        "started_at",
        "state",
        "waiters",
    )

    def __init__(
        self,
        handle: RunHandle,
        state: str,
        signal: RunSignal,
        queue: str | None = None,
        data: object = None,
    ) -> None:
        self.handle = handle
        self.state = state
        self.queue = queue if state == "pending" else None
        self.data = data
        self.seq = next(_seq)
        self.asked: str | None = None
        self.started_at: float | None = time.time() if state == "running" else None
        self.ended_at: float | None = None
        self.interrupted_at: float | None = None
        self.exit: str | None = None
        self.error: BaseException | None = None
        self.signal = signal
        self.done = threading.Event()
        self.waiters: list[tuple[asyncio.AbstractEventLoop, asyncio.Future]] = []

    @property
    def id(self) -> str:
        """The run's id."""
        return str(self.handle["run"])

    @property
    def carrier(self) -> str | None:
        """The id of the carrier the run's handle names."""
        value = self.handle.get("carrier")
        return None if value is None else str(value)

    def snapshot(self) -> RunStatus:
        """The record as a ``RunStatus``, frozen at this moment."""
        return RunStatus(
            handle=self.handle,  # type: ignore[arg-type]
            state=self.state,
            exit=self.exit,
            error=self.error,
            started_at=self.started_at,
            ended_at=self.ended_at,
            interrupted_at=self.interrupted_at,
        )


def _id(target: Mapping[str, object] | str) -> str:
    return target if isinstance(target, str) else str(target["run"])


def _carrier_id(carrier: Mapping[str, object] | str) -> str:
    return carrier if isinstance(carrier, str) else str(carrier["carrier"])


def _resolve(fut: asyncio.Future) -> None:
    if not fut.done():
        fut.set_result(None)


class RunBook:
    """Run records for one pool instance.

    Args:
        kept: how many ended records stay readable.
    """

    def __init__(self, kept: int = 1024) -> None:
        self._lock = threading.Lock()
        self._live: dict[str, RunRecord] = {}
        self._ended: collections.OrderedDict[str, RunRecord] = collections.OrderedDict()
        self._kept = kept

    # --- writes ---------------------------------------------------------

    def add(
        self,
        handle: RunHandle,
        *,
        state: str = "pending",
        queue: str | None = None,
        signal: RunSignal | None = None,
        data: object = None,
    ) -> RunRecord:
        """Open a record for a new run, ``pending`` (in ``queue``) or already ``running``."""
        if queue is not None and queue not in QUEUES:
            msg = f"queue must be one of {QUEUES}, not {queue!r}"
            raise ValueError(msg)
        record = RunRecord(handle, state, signal or RunSignal(), queue, data)
        with self._lock:
            self._live[_id(handle)] = record
        return record

    def start(self, target: Mapping[str, object] | str) -> bool:
        """Mark a pending run running, out of its queue. False when it is not live (revoked or ended)."""
        with self._lock:
            record = self._live.get(_id(target))
            if record is None:
                return False
            if record.state == "pending":
                record.state = "running"
                record.queue = None
                record.started_at = time.time()
            return True

    def ask(self, target: Mapping[str, object] | str, verb: str) -> RunRecord | None:
        """Note ``verb`` asked on a live run; the record, or None when it is not live.

        ``interrupted`` also stamps ``interrupted_at`` and sets the run's
        signal. ``stopped`` and ``killed`` move a running run to ``stopping``.
        """
        with self._lock:
            record = self._live.get(_id(target))
            if record is None:
                return None
            record.asked = stronger(record.asked, verb)
            if verb == "interrupted" and record.interrupted_at is None:
                record.interrupted_at = time.time()
            if verb in ("stopped", "killed") and record.state == "running":
                record.state = "stopping"
        if verb == "interrupted":
            record.signal.set()
        return record

    def stopping(self, target: Mapping[str, object] | str) -> None:
        """Mark a running run ``stopping`` (it was asked to end and has not yet)."""
        with self._lock:
            record = self._live.get(_id(target))
            if record is not None and record.state == "running":
                record.state = "stopping"

    def end(
        self,
        target: Mapping[str, object] | str,
        *,
        error: BaseException | None = None,
        failed: bool | None = None,
        cause: str | None = None,
        exit: str | None = None,
    ) -> RunStatus | None:
        """Close a live run's record and wake its waiters; its final status. Idempotent.

        Args:
            target: the run handle or its id.
            error: what it raised, kept on the status.
            failed: whether that counts as failing; defaults to ``error is not None``.
            cause: the carrier cause that ended it, if that is what did.
            exit: force this exit (``revoked``, ``lost``) instead of the rule.

        Returns:
            The status, or None when the run was not live (ended already).
        """
        with self._lock:
            record = self._end_locked(_id(target), error, failed, cause, exit)
            if record is None:
                return None
            waiters, record.waiters = record.waiters, []
            status = record.snapshot()
        self._wake(record, waiters)
        return status

    def revoke(self, target: Mapping[str, object] | str) -> bool:
        """End a run ``revoked`` if it is still pending, in one step; whether it was."""
        with self._lock:
            record = self._live.get(_id(target))
            if record is None or record.state != "pending":
                return False
            self._end_locked(record.id, None, False, None, "revoked")
            waiters, record.waiters = record.waiters, []
        self._wake(record, waiters)
        return True

    def revoke_queued(
        self, carrier: Mapping[str, object] | str | None = None, *, queue: str | None = None
    ) -> list[RunStatus]:
        """End every pending run matching ``carrier`` and ``queue`` as ``revoked``; their statuses."""
        ended: list[tuple[RunRecord, list]] = []
        with self._lock:
            for record in self._match(carrier, queue, pending=True):
                self._end_locked(record.id, None, False, None, "revoked")
                waiters, record.waiters = record.waiters, []
                ended.append((record, waiters))
            statuses = [record.snapshot() for record, _ in ended]
        for record, waiters in ended:
            self._wake(record, waiters)
        return statuses

    def end_carrier(
        self,
        carrier: Mapping[str, object] | str,
        *,
        cause: str | None,
        error: BaseException | None = None,
    ) -> list[RunStatus]:
        """A carrier ended: its started runs end by ``cause``, its queued ones ``revoked``.

        A started run's exit follows ``exit_of`` (``stopped`` and ``killed``
        count as verbs asked; ``crashed``, ``init_failed`` and
        ``parent_died`` make it ``lost``). ``error`` is kept on the started
        ones.
        """
        ended: list[tuple[RunRecord, list]] = []
        with self._lock:
            for record in self._match(carrier, None, pending=None):
                if record.state == "pending":
                    self._end_locked(record.id, None, False, None, "revoked")
                else:
                    self._end_locked(record.id, error, False, cause, None)
                waiters, record.waiters = record.waiters, []
                ended.append((record, waiters))
            statuses = [record.snapshot() for record, _ in ended]
        for record, waiters in ended:
            self._wake(record, waiters)
        return statuses

    # --- reads ----------------------------------------------------------

    def find(self, target: Mapping[str, object] | str) -> RunRecord | None:
        """The record, live or ended, or None."""
        tid = _id(target)
        with self._lock:
            return self._live.get(tid) or self._ended.get(tid)

    def status(self, target: Mapping[str, object] | str) -> RunStatus:
        """The run's status, alive or ended. Never blocks.

        Raises:
            UnknownHandle: never issued here, or its record is gone.
        """
        tid = _id(target)
        with self._lock:
            record = self._live.get(tid) or self._ended.get(tid)
            if record is None:
                raise UnknownHandle(tid)
            return record.snapshot()

    def live(self) -> list[RunRecord]:
        """Every live record, in the order they were added."""
        with self._lock:
            return sorted(self._live.values(), key=lambda r: r.seq)

    def queued(
        self, carrier: Mapping[str, object] | str | None = None, *, queue: str | None = None
    ) -> list[RunRecord]:
        """The pending runs, oldest first: on ``carrier`` and/or in ``queue`` when given."""
        with self._lock:
            return self._match(carrier, queue, pending=True)

    def on(self, carrier: Mapping[str, object] | str) -> list[RunRecord]:
        """Every live run whose handle names ``carrier``, oldest first, started or not."""
        with self._lock:
            return self._match(carrier, None, pending=None)

    def current(self, carrier: Mapping[str, object] | str) -> RunRecord | None:
        """The oldest started (running or stopping) live run on ``carrier``, or None."""
        with self._lock:
            started = self._match(carrier, None, pending=False)
        return started[0] if started else None

    def carrier_view(
        self, carrier: Mapping[str, object] | str
    ) -> tuple[RunHandle | None, tuple[RunHandle, ...]]:
        """``(run, queued)`` for a ``CarrierStatus``: the current run's handle and the queued runs' handles."""
        with self._lock:
            started = self._match(carrier, None, pending=False)
            waiting = self._match(carrier, None, pending=True)
        run = started[0].handle.copy() if started else None
        return run, tuple(r.handle.copy() for r in waiting)

    def wait(self, target: Mapping[str, object] | str, timeout: float | None = None) -> RunStatus:
        """Block until the run ends, at most ``timeout``; its status then. Never raises on timeout."""
        record = self.find(target)
        if record is None:
            raise UnknownHandle(_id(target))
        record.done.wait(timeout)
        return self.status(target)

    async def await_(
        self, target: Mapping[str, object] | str, timeout: float | None = None
    ) -> RunStatus:
        """Wait on the loop until the run ends, at most ``timeout``; its status then."""
        record = self.find(target)
        if record is None:
            raise UnknownHandle(_id(target))
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        with self._lock:
            if record.state == "ended":
                fut.set_result(None)
            else:
                record.waiters.append((loop, fut))
        try:
            await asyncio.wait({fut}, timeout=timeout)
        finally:
            with self._lock:
                record.waiters = [w for w in record.waiters if w[1] is not fut]
        return self.status(target)

    # --- internals ------------------------------------------------------

    def _match(
        self,
        carrier: Mapping[str, object] | str | None,
        queue: str | None,
        *,
        pending: bool | None,
    ) -> list[RunRecord]:
        """Live records by carrier, queue and pending-ness, oldest first. Lock held."""
        cid = None if carrier is None else _carrier_id(carrier)
        found = []
        for record in self._live.values():
            if cid is not None and record.carrier != cid:
                continue
            if pending is not None and (record.state == "pending") != pending:
                continue
            if queue is not None and record.queue != queue:
                continue
            found.append(record)
        return sorted(found, key=lambda r: r.seq)

    def _end_locked(
        self,
        tid: str,
        error: BaseException | None,
        failed: bool | None,
        cause: str | None,
        exit: str | None,
    ) -> RunRecord | None:
        record = self._live.pop(tid, None)
        if record is None:
            return None
        if failed is None:
            failed = error is not None
        record.exit = exit or exit_of(record.asked, failed=failed, cause=cause)
        record.error = error
        record.state = "ended"
        record.queue = None
        record.ended_at = time.time()
        self._ended[tid] = record
        while len(self._ended) > self._kept:
            self._ended.popitem(last=False)
        return record

    @staticmethod
    def _wake(record: RunRecord, waiters: list) -> None:
        record.done.set()
        for loop, fut in waiters:
            with contextlib.suppress(RuntimeError):  # that loop is closed already
                loop.call_soon_threadsafe(_resolve, fut)
