"""``TaskBook``: an executor's in-process task records, with exit waits and bounded history.

Every executor keeps one. A record goes ``pending`` -> ``running`` ->
(``stopping``) -> ``ended``; verbs asked on the way are kept (the strongest
wins), and ``end`` decides the exit by the protocol rule
(``status.exit_of``). Ended records stay readable for the last ``kept``
ends, then ``status`` raises ``UnknownHandle``.

Thread safe: one lock guards the books. ``wait`` blocks a thread on the
record's event; ``await_`` waits on the running loop for a future the end
resolves through that loop, so no thread is held.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import threading
import time
from typing import TYPE_CHECKING

from .errors import UnknownHandle
from .signal import TaskSignal
from .status import Status, exit_of, stronger


if TYPE_CHECKING:
    from collections.abc import Mapping


__all__ = ["TaskBook", "TaskRecord"]


class TaskRecord:
    """One task's live record. Read it through ``TaskBook``; fields change under its lock."""

    __slots__ = (
        "asked",
        "cause",
        "done",
        "ended_at",
        "error",
        "exit",
        "handle",
        "interrupted_at",
        "signal",
        "started_at",
        "state",
        "waiters",
    )

    def __init__(self, handle: dict[str, object], state: str, signal: TaskSignal) -> None:
        self.handle = handle
        self.state = state
        self.asked: str | None = None
        self.started_at: float | None = time.time() if state == "running" else None
        self.ended_at: float | None = None
        self.interrupted_at: float | None = None
        self.exit: str | None = None
        self.cause: str | None = None
        self.error: BaseException | None = None
        self.signal = signal
        self.done = threading.Event()
        self.waiters: list[tuple[asyncio.AbstractEventLoop, asyncio.Future]] = []

    def snapshot(self) -> Status:
        return Status(
            handle=self.handle,  # type: ignore[arg-type]
            level="task",
            state=self.state,
            exit=self.exit,
            cause=self.cause,
            error=self.error,
            started_at=self.started_at,
            ended_at=self.ended_at,
            interrupted_at=self.interrupted_at,
        )


def _id(target: Mapping[str, object] | str) -> str:
    return target if isinstance(target, str) else str(target["id"])


def _resolve(fut: asyncio.Future) -> None:
    if not fut.done():
        fut.set_result(None)


class TaskBook:
    """Task records for one executor instance.

    Args:
        kept: how many ended records stay readable.
    """

    def __init__(self, kept: int = 1024) -> None:
        self._lock = threading.Lock()
        self._live: dict[str, TaskRecord] = {}
        self._ended: collections.OrderedDict[str, TaskRecord] = collections.OrderedDict()
        self._kept = kept

    # --- writes ---------------------------------------------------------

    def add(
        self, handle: dict[str, object], *, state: str = "pending", signal: TaskSignal | None = None
    ) -> TaskRecord:
        """Open a record for a new task, ``pending`` or already ``running``."""
        record = TaskRecord(handle, state, signal or TaskSignal())
        with self._lock:
            self._live[_id(handle)] = record
        return record

    def start(self, target: Mapping[str, object] | str) -> bool:
        """Mark a pending task running. False when it is not live (revoked or ended)."""
        with self._lock:
            record = self._live.get(_id(target))
            if record is None:
                return False
            if record.state == "pending":
                record.state = "running"
                record.started_at = time.time()
            return True

    def ask(self, target: Mapping[str, object] | str, verb: str) -> TaskRecord | None:
        """Note ``verb`` asked on a live task; the record, or None when it is not live.

        ``interrupted`` also stamps ``interrupted_at`` and sets the task's
        signal. ``stopped`` and ``killed`` move it to ``stopping``.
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
        """Mark a running task ``stopping`` (it was asked to end and has not yet)."""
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
    ) -> Status | None:
        """Close a live task's record and wake its waiters; its final status. Idempotent.

        Args:
            target: the task handle or its id.
            error: what it raised, kept on the status.
            failed: whether that counts as failing; defaults to ``error is not None``.
            cause: the worker or owner cause that ended it, if that is what did.
            exit: force this exit (``revoked``, ``lost``) instead of the rule.

        Returns:
            The status, or None when the task was not live (ended already).
        """
        tid = _id(target)
        with self._lock:
            record = self._live.pop(tid, None)
            if record is None:
                return None
            if failed is None:
                failed = error is not None
            record.exit = exit or exit_of(record.asked, failed=failed, cause=cause)
            if record.exit in ("lost", "killed") and cause is not None:
                record.cause = cause
            record.error = error
            record.state = "ended"
            record.ended_at = time.time()
            self._ended[tid] = record
            while len(self._ended) > self._kept:
                self._ended.popitem(last=False)
            waiters, record.waiters = record.waiters, []
            status = record.snapshot()
        record.done.set()
        for loop, fut in waiters:
            with contextlib.suppress(RuntimeError):  # that loop is closed already
                loop.call_soon_threadsafe(_resolve, fut)
        return status

    # --- reads ----------------------------------------------------------

    def find(self, target: Mapping[str, object] | str) -> TaskRecord | None:
        """The record, live or ended, or None."""
        tid = _id(target)
        with self._lock:
            return self._live.get(tid) or self._ended.get(tid)

    def status(self, target: Mapping[str, object] | str) -> Status:
        """The task's status, alive or ended. Never blocks.

        Raises:
            UnknownHandle: never issued here, or its record is gone.
        """
        tid = _id(target)
        with self._lock:
            record = self._live.get(tid) or self._ended.get(tid)
            if record is None:
                raise UnknownHandle(tid)
            return record.snapshot()

    def live(self) -> list[TaskRecord]:
        """Every live record, in the order they were added."""
        with self._lock:
            return list(self._live.values())

    def wait(self, target: Mapping[str, object] | str, timeout: float | None = None) -> Status:
        """Block until the task ends, at most ``timeout``; its status then. Never raises on timeout."""
        record = self.find(target)
        if record is None:
            raise UnknownHandle(_id(target))
        record.done.wait(timeout)
        return self.status(target)

    async def await_(
        self, target: Mapping[str, object] | str, timeout: float | None = None
    ) -> Status:
        """Wait on the loop until the task ends, at most ``timeout``; its status then."""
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
