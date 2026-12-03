"""``TaskGroup``: the managed asyncio task executor, in this process (kind ``"tasks"``).

A group of asyncio tasks on the loop it was provided on. ``adispatch`` runs a
body as one task and hands back a task handle at once; the task may still be
pending, waiting for a slot when ``limit`` is set. Caps ``revoke``,
``interrupt``, ``cancel`` and ``stop``. No ``kill``: a task shares the host's
process and loop, so there is nothing to end by force.

What a task sees: the Context where the group was provided (captured in
``asetup``), plus ``init`` entered once, plus the shipped args frame, plus
its own ``TaskSignal``. Never the dispatcher's Context. Under an mp worker
that base is the worker's own Context, so whatever its init bound is visible
to every task.

The verbs on a task handle:

- ``revoke``: pending (waiting for a slot), so it is dropped before it takes
  one and never starts; exit ``revoked``. Started or ended: False.
- ``interrupt``: sets the task's signal. The body decides.
- ``cancel``: ``task.cancel()``, a ``CancelledError`` at the body's next
  await. A pending task never starts and ends ``cancelled``.
- ``stop``: interrupt, cancel at 60% of ``grace``, wait the rest. A body that
  swallows the cancel and keeps going stays ``stopping``; the status says so.

Closing the group (leaving the bracket) refuses new dispatches, revokes the
pending tasks, stops every running one under one ``grace``, then exits
``init``. A task still running past ``grace`` is left to the loop, logged,
and recorded ``lost``.

.. warning::

   No isolation. A body that blocks the loop (sync code that never awaits)
   stalls every task and the host with it, and a crash or an OOM takes the
   host. That is why there is no ``kill``. Put bodies that may block or
   crash on ``nustd.mp`` or ``nustd.cluster``.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import functools
import logging
import os
import socket
import time
from typing import TYPE_CHECKING, ClassVar

from nu.lang import wire
from nustd.executor._book import TaskBook
from nustd.executor.errors import ExecutorClosed, UnknownHandle, Unsupported
from nustd.executor.fabric import ExecutorFabric
from nustd.executor.handle import is_handle, new_ids
from nustd.executor.signal import bind_signal
from nustd.executor.status import Status


if TYPE_CHECKING:
    from collections.abc import Mapping

    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.executor._book import TaskRecord
    from nustd.executor.handle import Handle


__all__ = ["TaskGroup"]


log = logging.getLogger("nustd.tasks")

# Share of ``grace`` a stop waits on the interrupt before it cancels.
_POLITE = 0.6
# Ended records kept readable.
_KEPT = 1024


class TaskGroup(ExecutorFabric):
    """A group of asyncio tasks in this process, one per dispatched body.

    Args:
        name: the group's name, carried on every handle.
        limit: at most this many tasks run at once; the rest wait pending,
            in dispatch order. None runs every task at once.
        grace: the budget for ``stop`` when none is given, and for the close.
        init: a bracket entered once when the group comes up, inside the
            provide-site Context; every task sees what it binds. Exited
            last on close.
        strict: round-trip every body and its args through ``nu.lang.wire``
            (cloudpickle) at dispatch, so a body that could not cross to an
            mp worker fails here too, at dispatch.

    Notes:
        - Async only: the group lives on one loop. Under ``nu.run`` the
          ``Provide`` refuses it.
        - Every verb runs on the group's loop and never blocks it.
        - A body's error never raises at the dispatcher; it is kept on the
          task's Status and logged (``nustd.tasks``).
        - No isolation and no ``kill`` (see the module).
    """

    kind: ClassVar[str] = "tasks"
    capabilities: ClassVar[frozenset[str]] = frozenset({"revoke", "interrupt", "cancel", "stop"})
    async_only: ClassVar[bool] = True

    def __init__(
        self,
        *,
        name: str = "nu",
        limit: int | None = None,
        grace: float = 5.0,
        init: Bracket | None = None,
        strict: bool = False,
    ) -> None:
        if limit is not None and limit < 1:
            msg = f"TaskGroup limit must be at least 1 or None, not {limit!r}"
            raise ValueError(msg)
        self.name = name
        self.limit = limit
        self.grace = grace
        self.init = init
        self.strict = strict
        self.ids = new_ids()
        self._book = TaskBook(kept=_KEPT)
        self._tasks: dict[str, asyncio.Task] = {}
        self._slots: asyncio.Semaphore | None = None
        self._ctx: Context | None = None
        self._vars: contextvars.Context | None = None
        self._stack: contextlib.AsyncExitStack | None = None
        self._closed = False

    def __repr__(self) -> str:
        return f"TaskGroup(name={self.name!r}, limit={self.limit!r}, owner={self.ids.owner!r})"

    # --- lifecycle -------------------------------------------------------

    async def asetup(self, ctx: Context) -> None:
        """Capture the provide-site Context, enter ``init`` on it once."""
        self._slots = None if self.limit is None else asyncio.Semaphore(self.limit)
        self._vars = contextvars.copy_context()
        if self.init is None:
            self._ctx = ctx
            return
        stack = contextlib.AsyncExitStack()
        await stack.__aenter__()
        try:
            self._ctx = await stack.enter_async_context(self.init._aenter(ctx))
        except BaseException:
            await stack.aclose()
            raise
        self._stack = stack

    async def acleanup(self) -> None:
        """Close: refuse dispatches, revoke pending, stop the rest within ``grace``, exit ``init``.

        A task still running at the deadline is left to the loop, logged,
        and recorded ``lost``. A cancellation landing meanwhile cancels
        every task still known before it goes on up.
        """
        self._closed = True
        try:
            await self._close_tasks()
        except BaseException:
            for task in list(self._tasks.values()):
                task.cancel()
            raise
        finally:
            stack, self._stack = self._stack, None
            if stack is not None:
                await stack.aclose()

    async def _close_tasks(self) -> None:
        deadline = time.monotonic() + self.grace
        running: list[str] = []
        for record in self._book.live():
            tid = str(record.handle["id"])
            if record.state == "pending":
                self._drop(tid, "revoked")
            else:
                self._book.ask(tid, "interrupted")
                self._book.ask(tid, "stopped")
                running.append(tid)
        if not running:
            return
        await self._settle(running, deadline - (1 - _POLITE) * self.grace)
        for tid in running:
            if self._live(tid):
                self._cancel_task(tid)
        await self._settle(running, deadline)
        for tid in running:
            status = self._book.end(tid, exit="lost")
            if status is not None:
                log.warning(
                    "task group %s: task %s outlived the close's grace (%.1fs); left to the loop",
                    self.name,
                    tid,
                    self.grace,
                )

    async def _settle(self, tids: list[str], until: float) -> None:
        tasks = [self._tasks[t] for t in tids if t in self._tasks and not self._tasks[t].done()]
        timeout = max(until - time.monotonic(), 0.0)
        if tasks and timeout > 0:
            await asyncio.wait(tasks, timeout=timeout)

    # --- dispatch --------------------------------------------------------

    async def adispatch(self, term: object, worker: object = None) -> Handle:
        """Run ``term`` as a task; its handle at once (the task may still be pending).

        Raises:
            Unsupported: ``worker`` given (no workers here).
            ExecutorClosed: the group is closed or closing.
        """
        if worker is not None:
            raise Unsupported(self.kind, "dispatch", "worker= needs cap 'workers'")
        if self._closed:
            raise ExecutorClosed(f"task group {self.name} is closed", cause="stopped")
        if self._ctx is None:
            msg = f"task group {self.name}: not set up; provide it with tasks.group(...)"
            raise RuntimeError(msg)
        if self.strict:
            term = wire.loads(wire.dumps(term))
        n = self.ids.next()
        handle: dict[str, object] = {
            **self.ids.base(self.kind, "task"),
            "id": f"tasks:{self.ids.owner}:t{n}",
            "group": self.name,
            "task": n,
        }
        record = self._book.add(handle, state="pending")
        tid = str(handle["id"])
        runner = self._run(tid, term, record)
        # The task runs in a copy of the provide site's contextvars, not the dispatcher's.
        task = self._vars.run(asyncio.get_running_loop().create_task, runner)  # type: ignore[union-attr]
        self._tasks[tid] = task
        task.add_done_callback(functools.partial(self._forget, tid))
        return dict(handle)  # type: ignore[return-value]

    def _forget(self, tid: str, _task: asyncio.Task) -> None:
        self._tasks.pop(tid, None)

    async def _run(self, tid: str, term: object, record: TaskRecord) -> None:
        from nu.lang.helpers import compile as compile_term
        from nu.lang.helpers.evaluation import aeval

        slots = self._slots
        holding = False
        try:
            if slots is not None:
                await slots.acquire()
                holding = True
            if not self._book.start(tid):
                return  # revoked while it waited
            program = compile_term(term)  # type: ignore[arg-type]
            await aeval(program, bind_signal(self._ctx, record.signal))  # type: ignore[arg-type]
        except asyncio.CancelledError:
            if record.asked is None:
                # Nobody here asked: the loop or an outer scope is tearing it down.
                self._book.end(tid, cause="crashed")
            else:
                self._book.end(tid)
            raise
        except BaseException as exc:
            status = self._book.end(tid, error=exc)
            if status is not None and status.exit == "failed":
                log.warning("task group %s: task %s failed: %r", self.name, tid, exc)
            if not isinstance(exc, Exception):
                raise
        else:
            self._book.end(tid)
        finally:
            if holding:
                slots.release()  # type: ignore[union-attr]

    # --- verbs -----------------------------------------------------------

    async def arevoke(self, task: object) -> bool:
        """Drop a pending task so it never starts; False once started or ended."""
        tid = self._own(task, "revoke")
        record = self._book.find(tid)
        if record is None or record.state != "pending":
            return False
        return self._drop(tid, "revoked")

    async def ainterrupt(self, target: object) -> None:
        """Set the task's interrupt flag. Returns at once; no effect once ended."""
        tid = self._own(target, "interrupt")
        self._book.ask(tid, "interrupted")

    async def acancel(self, target: object) -> None:
        """Raise ``CancelledError`` into the body at its next await; a pending task never starts."""
        tid = self._own(target, "cancel")
        record = self._book.ask(tid, "cancelled")
        if record is None:
            return
        if record.state == "pending":
            self._drop(tid, None)
        else:
            self._cancel_task(tid)

    async def astop(self, target: object, grace: float | None = None) -> Status:
        """Interrupt, cancel at 60% of ``grace``, wait the rest; the status then.

        A task that swallows the cancel stays ``stopping``. The cancel goes
        out even when the caller is cancelled during the wait.
        """
        tid = self._own(target, "stop")
        grace = self.grace if grace is None else float(grace)
        record = self._book.ask(tid, "interrupted")
        if record is None:
            return self._book.status(tid)
        self._book.ask(tid, "stopped")
        if record.state == "pending":
            self._drop(tid, None)
            return self._book.status(tid)
        start = time.monotonic()
        try:
            status = await self._book.await_(tid, _POLITE * grace)
            if status.alive:
                self._cancel_task(tid)
                left = max(start + grace - time.monotonic(), 0.0)
                status = await self._book.await_(tid, left)
        except asyncio.CancelledError:
            self._cancel_task(tid)
            raise
        return status

    def status(self, target: object) -> Status:
        """The task's record, alive or ended; a handle another group issued reads ``probe``."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return type(self).probe(target)  # type: ignore[arg-type]
        return self._book.status(self._own(target, "status"))

    async def await_exit(self, target: object, timeout: float | None = None) -> Status:
        """Wait until the task ended, at most ``timeout``; its status then. Never raises on timeout."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return type(self).probe(target)  # type: ignore[arg-type]
        return await self._book.await_(self._own(target, "wait"), timeout)

    # --- by handle -------------------------------------------------------

    @classmethod
    def probe(cls, handle: Mapping[str, object]) -> Status:
        """What can be said about a tasks handle from outside its group.

        A task lives in its owner's process. When that process is gone (same
        host, ``owner_pid`` no longer exists) the task ended ``lost``, cause
        ``crashed``. When it is alive, or on another host, only the owning
        group knows: ``UnknownHandle``.
        """
        pid = handle.get("owner_pid")
        if handle.get("host") == socket.gethostname() and isinstance(pid, int):
            if not _pid_alive(pid):
                return Status(
                    handle=dict(handle),  # type: ignore[arg-type]
                    level="task",
                    state="ended",
                    exit="lost",
                    cause="crashed",
                )
        msg = f"{handle.get('id')}: owned by a task group elsewhere, its status lives there"
        raise UnknownHandle(msg)

    # --- internals -------------------------------------------------------

    def _own(self, target: object, verb: str) -> str:
        """The task id of ``target``, a handle this group issued (or its id)."""
        if isinstance(target, str):
            return target
        if not is_handle(target):
            msg = f"{verb}: {target!r} is not a task handle"
            raise TypeError(msg)
        if target.get("level") != "task":  # type: ignore[attr-defined]
            raise Unsupported(self.kind, verb, "a task group has no workers, only task handles")
        if not self.owns(target):  # type: ignore[arg-type]
            msg = f"{target['id']}: not issued by this task group"  # type: ignore[index]
            raise UnknownHandle(msg)
        return str(target["id"])  # type: ignore[index]

    def _live(self, tid: str) -> bool:
        record = self._book.find(tid)
        return record is not None and record.state != "ended"

    def _drop(self, tid: str, how: str | None) -> bool:
        """End a pending task before it starts (exit ``how``, else the verb asked) and cancel its waiter."""
        status = self._book.end(tid, exit=how) if how else self._book.end(tid)
        task = self._tasks.get(tid)
        if task is not None:
            task.cancel()
        return status is not None

    def _cancel_task(self, tid: str) -> None:
        task = self._tasks.get(tid)
        if task is not None and not task.done():
            task.cancel()


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
