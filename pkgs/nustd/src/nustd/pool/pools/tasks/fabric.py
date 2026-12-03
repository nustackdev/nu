"""``TaskPool``: asyncio tasks in this process as a pool (kind ``"tasks"``).

A pool of asyncio tasks on the loop it was provided on. ``adispatch`` runs a
body as one asyncio task and hands back a run handle at once; the run may
still be pending, waiting for a slot when ``limit`` is set. Caps ``revoke``,
``interrupt``, ``cancel`` and ``stop``. No ``kill``: a run shares the host's
process and loop, so there is nothing to end by force.

What a run sees: the Context where the pool was provided (captured in
``asetup``), plus ``ctx`` entered once, plus the shipped args frame, plus
its own ``RunSignal``. Never the dispatcher's Context. Under an mp carrier
that base is the carrier's own Context, so whatever its ctx bound is
visible to every run.

The verbs on a run handle:

- ``revoke``: pending (waiting for a slot), so it is dropped before it takes
  one and never starts; exit ``revoked``. Started or ended: False.
- ``interrupt``: sets the run's signal. The body decides.
- ``cancel``: ``task.cancel()``, a ``CancelledError`` at the body's next
  await. A pending run never starts and ends ``cancelled``.
- ``stop``: interrupt, cancel at 60% of ``grace``, wait the rest. A body that
  swallows the cancel and keeps going stays ``stopping``; the status says so.

Closing the pool (leaving the bracket) refuses new dispatches, revokes the
pending runs, stops every running one under one ``grace``, then exits
``ctx``. A run still going past ``grace`` is left to the loop, logged, and
recorded ``lost``.

.. warning::

   No isolation. A body that blocks the loop (sync code that never awaits)
   stalls every run and the host with it, and a crash or an OOM takes the
   host. That is why there is no ``kill``. Put bodies that may block or
   crash on ``mp`` or ``cluster``.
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
from nustd.pool.book import RunBook
from nustd.pool.errors import PoolClosed, UnknownHandle
from nustd.pool.fabric import PoolFabric
from nustd.pool.handle import is_carrier, is_handle, new_ids
from nustd.pool.records import RunStatus
from nustd.pool.signal import bind_signal


if TYPE_CHECKING:
    from collections.abc import Mapping

    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.pool.book import RunRecord
    from nustd.pool.handle import Handle


__all__ = ["TaskPool"]


log = logging.getLogger("nustd.tasks")

# Share of ``grace`` a stop waits on the interrupt before it cancels.
_POLITE = 0.6
# Ended records kept readable.
_KEPT = 1024


class TaskPool(PoolFabric):
    """Asyncio tasks in this process, one per run.

    Args:
        name: the pool's name, carried on every handle.
        limit: at most this many runs at once; the rest wait pending, in
            dispatch order. None runs every run at once.
        grace: the budget for ``stop`` when none is given, and for the close.
        ctx: a bracket entered once when the pool comes up, inside the
            provide-site Context; every run sees what it binds. Exited last
            on close. (Shared by every run for now; per carrier is the
            protocol's rule.)
        strict: round-trip every body and its args through ``nu.lang.wire``
            (cloudpickle) at dispatch, so a body that could not cross to an
            mp carrier fails here too, at dispatch.

    Notes:
        - Async only: the pool lives on one loop. Under ``nu.run`` the
          ``Provide`` refuses it.
        - Every verb runs on the pool's loop and never blocks it.
        - A body's error never raises at the dispatcher; it is kept on the
          run's status and logged (``nustd.tasks``).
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
        ctx: Bracket | None = None,
        strict: bool = False,
    ) -> None:
        if limit is not None and limit < 1:
            msg = f"TaskPool limit must be at least 1 or None, not {limit!r}"
            raise ValueError(msg)
        self.name = name
        self.limit = limit
        self.grace = grace
        self.ctx = ctx
        self.strict = strict
        self.ids = new_ids()
        self._book = RunBook(kept=_KEPT)
        self._tasks: dict[str, asyncio.Task] = {}
        self._slots: asyncio.Semaphore | None = None
        self._base: Context | None = None
        self._vars: contextvars.Context | None = None
        self._stack: contextlib.AsyncExitStack | None = None
        self._closed = False

    def __repr__(self) -> str:
        return f"TaskPool(name={self.name!r}, limit={self.limit!r}, owner={self.ids.owner!r})"

    # --- lifecycle -------------------------------------------------------

    async def asetup(self, ctx: Context) -> None:
        """Capture the provide-site Context, enter ``ctx`` on it once."""
        self._slots = None if self.limit is None else asyncio.Semaphore(self.limit)
        self._vars = contextvars.copy_context()
        if self.ctx is None:
            self._base = ctx
            return
        stack = contextlib.AsyncExitStack()
        await stack.__aenter__()
        try:
            self._base = await stack.enter_async_context(self.ctx._aenter(ctx))
        except BaseException:
            await stack.aclose()
            raise
        self._stack = stack

    async def acleanup(self) -> None:
        """Close: refuse dispatches, revoke pending, stop the rest within ``grace``, exit ``ctx``.

        A run still going at the deadline is left to the loop, logged,
        and recorded ``lost``. A cancellation landing meanwhile cancels
        every asyncio task still known before it goes on up.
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
            tid = str(record.handle["run"])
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
                    "task pool %s: run %s outlived the close's grace (%.1fs); left to the loop",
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

    async def adispatch(self, term: object, carrier: object = None) -> Handle:
        """Run ``term`` as one asyncio task; its run handle at once (the run may still be pending).

        Each run names a carrier of its own (its asyncio task), made here;
        held carriers are not built yet.

        Raises:
            NotImplementedError: ``carrier`` given (held carriers, not built yet).
            PoolClosed: the pool is closed or closing.
        """
        if carrier is not None:
            msg = "tasks: held carriers are not built yet"
            raise NotImplementedError(msg)
        if self._closed:
            raise PoolClosed(f"task pool {self.name} is closed", cause="stopped")
        if self._base is None:
            msg = f"task pool {self.name}: not set up; provide it with tasks.pool(...)"
            raise RuntimeError(msg)
        if self.strict:
            term = wire.loads(wire.dumps(term))
        handle = self.ids.run(self.ids.carrier(self.kind, pool=self.name))
        record = self._book.add(handle, state="pending", queue="pool")
        tid = str(handle["run"])
        runner = self._run(tid, term, record)
        # The task runs in a copy of the provide site's contextvars, not the dispatcher's.
        task = self._vars.run(asyncio.get_running_loop().create_task, runner)  # type: ignore[union-attr]
        self._tasks[tid] = task
        task.add_done_callback(functools.partial(self._forget, tid))
        return dict(handle)  # type: ignore[return-value]

    def _forget(self, tid: str, _task: asyncio.Task) -> None:
        self._tasks.pop(tid, None)

    async def _run(self, tid: str, term: object, record: RunRecord) -> None:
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
            await aeval(program, bind_signal(self._base, record.signal))  # type: ignore[arg-type]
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
                log.warning("task pool %s: run %s failed: %r", self.name, tid, exc)
            if not isinstance(exc, Exception):
                raise
        else:
            self._book.end(tid)
        finally:
            if holding:
                slots.release()  # type: ignore[union-attr]

    # --- verbs -----------------------------------------------------------

    async def arevoke(self, run: object) -> bool:
        """Drop a pending run so it never starts; False once started or ended."""
        tid = self._own(run, "revoke")
        record = self._book.find(tid)
        if record is None or record.state != "pending":
            return False
        return self._drop(tid, "revoked")

    async def ainterrupt(self, target: object) -> None:
        """Set the run's interrupt flag. Returns at once; no effect once ended."""
        tid = self._own(target, "interrupt")
        self._book.ask(tid, "interrupted")

    async def acancel(self, target: object) -> None:
        """Raise ``CancelledError`` into the body at its next await; a pending run never starts."""
        tid = self._own(target, "cancel")
        record = self._book.ask(tid, "cancelled")
        if record is None:
            return
        if record.state == "pending":
            self._drop(tid, None)
        else:
            self._cancel_task(tid)

    async def astop(self, target: object, grace: float | None = None) -> RunStatus:
        """Interrupt, cancel at 60% of ``grace``, wait the rest; the status then.

        A run that swallows the cancel stays ``stopping``. The cancel goes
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

    def status(self, target: object) -> RunStatus:
        """The run's record, alive or ended; a handle another pool issued reads ``probe``."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return type(self).probe(target)  # type: ignore[arg-type]
        return self._book.status(self._own(target, "status"))

    async def await_exit(self, target: object, timeout: float | None = None) -> RunStatus:
        """Wait until the run ended, at most ``timeout``; its status then. Never raises on timeout."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return type(self).probe(target)  # type: ignore[arg-type]
        return await self._book.await_(self._own(target, "wait"), timeout)

    # --- by handle -------------------------------------------------------

    @classmethod
    def probe(cls, handle: Mapping[str, object]) -> RunStatus:
        """What can be said about a tasks handle from outside its pool.

        A run lives in its owner's process. When that process is gone (same
        host, ``owner_pid`` no longer exists) the run ended ``lost``. When it
        is alive, or on another host, only the owning pool knows:
        ``UnknownHandle``.
        """
        pid = handle.get("owner_pid")
        if handle.get("host") == socket.gethostname() and isinstance(pid, int):
            if not _pid_alive(pid):
                return RunStatus(
                    handle=dict(handle),  # type: ignore[arg-type]
                    state="ended",
                    exit="lost",
                )
        msg = f"{handle.get('run') or handle.get('carrier')}: owned by a task pool elsewhere"
        raise UnknownHandle(msg)

    # --- internals -------------------------------------------------------

    def _own(self, target: object, verb: str) -> str:
        """The run id of ``target``, a handle this pool issued (or its id)."""
        if isinstance(target, str):
            return target
        if not is_handle(target):
            msg = f"{verb}: {target!r} is not a run handle"
            raise TypeError(msg)
        if is_carrier(target):  # type: ignore[arg-type]
            msg = f"tasks {verb} on a carrier handle: held carriers are not built yet"
            raise NotImplementedError(msg)
        if not self.owns(target):  # type: ignore[arg-type]
            msg = f"{target['run']}: not issued by this task pool"  # type: ignore[index]
            raise UnknownHandle(msg)
        return str(target["run"])  # type: ignore[index]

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
