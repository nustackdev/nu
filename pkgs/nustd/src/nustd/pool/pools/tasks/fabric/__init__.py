"""``TaskPool``: asyncio tasks in this process as a pool (kind ``"tasks"``).

A pool of carriers on the loop it was provided on. A carrier is an asyncio
task and runs one Nu at a time. Two ways a run gets one:

- placed by the pool (``dispatch(body)``): a fresh asyncio task of its own,
  made per run and too cheap to notice. At most ``limit`` of these run at
  once; the rest wait pending in the pool queue, in dispatch order.
- held (``launch(ctx)``, then ``dispatch(body, carrier)``): a resident task
  that keeps its ctx open and runs what is sent to it, one at a time; a run
  sent while it is busy waits pending on it, in order. Held carriers are
  the caller's own: ``limit`` does not count them.

Caps ``revoke``, ``interrupt``, ``cancel`` and ``stop``. No ``kill``: a
carrier shares the host's process and loop, so there is nothing to end by
force.

What a run sees: the Context where the pool was provided (captured in
``asetup``), plus its carrier's ctx, plus the shipped args frame, plus its
own ``RunSignal``. Never the dispatcher's Context. A carrier's ctx is the
pool's ``ctx`` (or the one ``launch`` gave), entered once when the carrier
comes up and torn down once when it ends, per carrier, never shared: a
placed run's carrier enters it around that one run, a held carrier around
everything sent to it. Under an mp carrier the provide-site Context is the
process's own, so whatever its ctx bound is visible to every run.

The verbs on a run handle:

- ``revoke``: pending (in the pool queue or on a held carrier), so it is
  dropped and never starts; exit ``revoked``. Started or ended: False.
- ``interrupt``: sets the run's signal. The body decides.
- ``cancel``: ``task.cancel()`` on the run's task, a ``CancelledError`` at
  the body's next await. A pending run never starts and ends ``cancelled``.
  A held carrier serves on.
- ``stop``: interrupt, cancel at 60% of ``grace``, wait the rest. A body that
  swallows the cancel and keeps going stays ``stopping``; the status says so.

On a carrier handle:

- ``stop``: no new runs, its queued runs end ``revoked``, its run is stopped
  as above, then its ctx is torn down; cause ``stopped``.
- ``status`` / ``wait``: its ``CarrierStatus`` (current run, queued runs,
  recent errors).

Closing the pool (leaving the bracket) refuses new launches and dispatches,
revokes every pending run, stops every running run and every held carrier
under one ``grace``. A run still going past ``grace`` is left to the loop,
logged, and recorded ``lost``.

.. warning::

   No isolation. A body that blocks the loop (sync code that never awaits)
   stalls every run and the host with it, and a crash or an OOM takes the
   host. That is why there is no ``kill``. Put bodies that may block or
   crash on ``mp`` or ``cluster``.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import contextvars
import functools
import logging
import os
import socket
import time
from typing import TYPE_CHECKING, ClassVar

from nu.lang import wire
from nustd.pool.fabric import PoolFabric
from nustd.pool.fabric.book import RunBook
from nustd.pool.fabric.errors import Cancelled, CarrierGone, PoolClosed, UnknownHandle, Unsupported
from nustd.pool.fabric.handle import carrier_of, is_carrier, is_handle, new_ids
from nustd.pool.fabric.records import CarrierStatus, RunStatus
from nustd.pool.fabric.signal import bind_signal


if TYPE_CHECKING:
    from collections.abc import Mapping

    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.pool.fabric.book import RunRecord
    from nustd.pool.fabric.handle import Handle


__all__ = ["TaskPool"]


log = logging.getLogger("nustd.pool.pools.tasks")

# Share of ``grace`` a stop waits on the interrupt before it cancels.
_POLITE = 0.6
# Ended records (runs and carriers) kept readable.
_KEPT = 1024
# Last run errors a carrier keeps for its status.
_ERRORS = 16


class _Ticket:
    """A run's slot in the book (``RunRecord.data``): its body and, once it returned, its value."""

    __slots__ = ("returned", "term", "value")

    def __init__(self, term: object) -> None:
        self.term = term
        self.value: object = None
        self.returned = False


class _Carrier:
    """One carrier: a held resident task, or the task of one placed run.

    Attributes:
        handle: its carrier handle.
        held: launched and held (True) or placed for one run (False).
        ctx: the bracket it keeps open, or None.
        state: ``pending``, ``running``, ``stopping`` or ``ended``.
        cause: why it ended, once ended.
        task: the resident task (held) or the run's task (placed).
        run_task: a held carrier's current run's task.
        wake: set when a held carrier has something new to look at.
        up: resolved once a held carrier's ctx is entered (or failed).
        ending: a held carrier was asked to end; it takes no new runs.
        errors: its runs' last ``(run id, error)`` pairs.
    """

    __slots__ = (
        "cause",
        "ctx",
        "ended_at",
        "ending",
        "errors",
        "handle",
        "held",
        "run_id",
        "run_task",
        "started_at",
        "state",
        "task",
        "up",
        "wake",
    )

    def __init__(self, handle: dict[str, object], *, held: bool, ctx: Bracket | None) -> None:
        self.handle = handle
        self.held = held
        self.ctx = ctx
        self.state = "pending"
        self.cause: str | None = None
        self.task: asyncio.Task | None = None
        self.run_task: asyncio.Task | None = None
        self.run_id: str | None = None
        self.wake = asyncio.Event()
        self.up: asyncio.Future | None = None
        self.ending = False
        self.errors: collections.deque = collections.deque(maxlen=_ERRORS)
        self.started_at: float | None = None
        self.ended_at: float | None = None

    @property
    def id(self) -> str:
        return str(self.handle["carrier"])


class TaskPool(PoolFabric):
    """Asyncio tasks in this process: a fresh one per placed run, or a held resident one.

    Args:
        name: the pool's name, carried on every handle.
        limit: at most this many placed runs (carriers the pool provisions
            itself) at once; the rest wait pending in the pool queue, in
            dispatch order. None runs every placed run at once. Held
            carriers are not counted.
        grace: the budget for ``stop`` when none is given, and for the close.
        ctx: a bracket every carrier keeps open for its life, each its own,
            entered on the provide-site Context. ``launch(ctx)`` overrides it
            for one carrier.
        strict: round-trip every body and its args through ``nu.lang.wire``
            (cloudpickle) at dispatch, so a body that could not cross to an
            mp carrier fails here too, at dispatch.

    Notes:
        - Async only: the pool lives on one loop. Under ``nu.run`` the
          ``Provide`` refuses it.
        - Every verb runs on the pool's loop and never blocks it.
        - A body's error never raises at the dispatcher; it is kept on the
          run's status and logged (``nustd.pool.pools.tasks``).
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
        self._carriers: dict[str, _Carrier] = {}
        self._gone: collections.OrderedDict[str, _Carrier] = collections.OrderedDict()
        self._slots: asyncio.Semaphore | None = None
        self._site: Context | None = None
        self._vars: contextvars.Context | None = None
        self._closed = False

    def __repr__(self) -> str:
        return f"TaskPool(name={self.name!r}, limit={self.limit!r}, owner={self.ids.owner!r})"

    # --- lifecycle -------------------------------------------------------

    async def asetup(self, ctx: Context) -> None:
        """Capture the provide-site Context and contextvars; carriers enter their ctx on them."""
        self._slots = None if self.limit is None else asyncio.Semaphore(self.limit)
        self._vars = contextvars.copy_context()
        self._site = ctx

    async def acleanup(self) -> None:
        """Close: refuse launches and dispatches, revoke pending, stop the rest within ``grace``.

        A run still going at the deadline is left to the loop, logged, and
        recorded ``lost``. A cancellation landing meanwhile cancels every
        asyncio task still known before it goes on up.
        """
        self._closed = True
        try:
            await self._close()
        except BaseException:
            for task in self._all_tasks():
                task.cancel()
            raise

    def _all_tasks(self) -> list[asyncio.Task]:
        tasks = list(self._tasks.values())
        tasks += [c.task for c in self._carriers.values() if c.task is not None]
        return tasks

    async def _close(self) -> None:
        deadline = time.monotonic() + self.grace
        polite = deadline - (1 - _POLITE) * self.grace
        held = [c for c in self._carriers.values() if c.held]
        for carrier in held:
            self._begin_stop(carrier)
        running: list[str] = []
        for record in self._book.live():
            tid = record.id
            if record.state == "pending":
                self._drop(tid, "revoked")
            elif not self._on_held(record):
                self._book.ask(tid, "interrupted")
                self._book.ask(tid, "stopped")
                running.append(tid)
        residents = [c.task for c in held if c.task is not None]
        await self._settle(running, residents, polite)
        for tid in running:
            if self._live(tid):
                self._cancel_task(tid)
        for carrier in held:
            self._cancel_run(carrier)
        await self._settle(running, residents, deadline)
        for tid in running:
            if self._book.end(tid, exit="lost") is not None:
                log.warning(
                    "task pool %s: run %s outlived the close's grace (%.1fs); left to the loop",
                    self.name,
                    tid,
                    self.grace,
                )
        late = [c for c in held if c.task is not None and not c.task.done()]
        for carrier in late:
            carrier.task.cancel()  # type: ignore[union-attr]
        if late:
            # The resident tears its ctx down on the way out; give it the grace once more.
            await asyncio.wait([c.task for c in late], timeout=self.grace)  # type: ignore[misc]

    async def _settle(self, tids: list[str], residents: list[asyncio.Task], until: float) -> None:
        tasks = [self._tasks[t] for t in tids if t in self._tasks and not self._tasks[t].done()]
        tasks += [t for t in residents if not t.done()]
        timeout = max(until - time.monotonic(), 0.0)
        if tasks and timeout > 0:
            await asyncio.wait(tasks, timeout=timeout)

    # --- carriers --------------------------------------------------------

    async def alaunch(self, ctx: Bracket | None = None) -> Handle:
        """Provision a held carrier (a resident asyncio task) with its own ctx; its handle once up.

        ``ctx`` overrides the pool's. Returns once the ctx is entered.

        Raises:
            PoolClosed: the pool is closed or closing.
            CarrierGone: its ctx failed to enter (cause ``init_failed``).
        """
        self._check_open()
        handle = self.ids.carrier(self.kind, pool=self.name)
        carrier = _Carrier(handle, held=True, ctx=self.ctx if ctx is None else ctx)
        loop = asyncio.get_running_loop()
        carrier.up = loop.create_future()
        self._carriers[carrier.id] = carrier
        # The resident runs in a copy of the provide site's contextvars, not the launcher's.
        carrier.task = self._vars.run(loop.create_task, self._serve(carrier))  # type: ignore[union-attr]
        carrier.task.add_done_callback(functools.partial(self._carrier_done, carrier, None))
        error = await asyncio.shield(carrier.up)
        if error is not None:
            msg = f"task pool {self.name}: carrier {carrier.id} failed to enter its ctx: {error!r}"
            raise CarrierGone(msg, handle=handle, cause="init_failed") from error
        return dict(handle)  # type: ignore[return-value]

    def carriers(self) -> list[Handle]:
        """The live carriers: every held one, and the task of every placed run now running."""
        return [
            dict(c.handle)  # type: ignore[misc]
            for c in self._carriers.values()
            if c.held or c.state in ("running", "stopping")
        ]

    async def _serve(self, carrier: _Carrier) -> None:
        """A held carrier's life: enter its ctx, run its queue one at a time, tear the ctx down."""
        stack = contextlib.AsyncExitStack()
        try:
            try:
                base = await self._enter(stack, carrier.ctx)
            except Exception as exc:
                log.warning("task pool %s: carrier %s ctx failed: %r", self.name, carrier.id, exc)
                carrier.cause = "init_failed"
                carrier.errors.append((carrier.id, exc))
                _resolve(carrier.up, exc)
                return
            carrier.started_at = time.time()
            carrier.state = "stopping" if carrier.ending else "running"
            _resolve(carrier.up, None)
            while not carrier.ending:
                queued = self._book.queued(carrier.handle)
                if not queued:
                    carrier.wake.clear()
                    await carrier.wake.wait()
                    continue
                record = queued[0]
                if not self._book.start(record.id):
                    continue
                await self._serve_one(carrier, record, base)
        except asyncio.CancelledError:
            if carrier.cause is None and not carrier.ending:
                # Nobody here asked: the loop or an outer scope is tearing it down.
                carrier.cause = "crashed"
            raise
        finally:
            _resolve(carrier.up, None)
            self._lose_current(carrier)
            try:
                await stack.aclose()
            except Exception as exc:
                log.warning(
                    "task pool %s: carrier %s ctx teardown failed: %r", self.name, carrier.id, exc
                )
                carrier.errors.append((carrier.id, exc))
            finally:
                self._carrier_ended(carrier, carrier.cause or "stopped")

    async def _serve_one(self, carrier: _Carrier, record: RunRecord, base: Context) -> None:
        """Run one record on a held carrier, in a task of its own so a cancel ends only the run."""
        task = asyncio.get_running_loop().create_task(self._eval(record, base, carrier))
        self._tasks[record.id] = task
        task.add_done_callback(functools.partial(self._forget, record.id))
        carrier.run_task, carrier.run_id = task, record.id
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            task.cancel()
            raise
        finally:
            if task.done():
                carrier.run_task = carrier.run_id = None
                self._end_unasked(record)

    def _lose_current(self, carrier: _Carrier) -> None:
        """A held carrier going down with its run still going: cancel it, record it ``lost``."""
        task, tid = carrier.run_task, carrier.run_id
        carrier.run_task = carrier.run_id = None
        if task is None or task.done() or tid is None:
            return
        task.cancel()
        if self._book.end(tid, exit="lost") is not None:
            log.warning(
                "task pool %s: run %s outlived its carrier %s; left to the loop",
                self.name,
                tid,
                carrier.id,
            )

    def _carrier_done(
        self, carrier: _Carrier, record: RunRecord | None, _task: asyncio.Task
    ) -> None:
        """A carrier's task finished; close what a cancel before its first step left open."""
        _resolve(carrier.up, CarrierGone("cancelled before it came up", cause="crashed"))
        if record is not None:
            self._end_unasked(record)
        if carrier.state != "ended":
            self._carrier_ended(
                carrier, carrier.cause or ("stopped" if carrier.ending else "crashed")
            )

    def _end_unasked(self, record: RunRecord) -> None:
        """End a run still open: by the verb asked, else ``lost`` (its task was torn down)."""
        if record.state != "ended":
            self._book.end(record.id, cause=None if record.asked else "crashed")

    def _carrier_ended(self, carrier: _Carrier, cause: str) -> None:
        if carrier.state == "ended":
            return
        carrier.state = "ended"
        carrier.cause = cause
        carrier.ended_at = time.time()
        self._book.end_carrier(carrier.handle, cause=cause)
        self._carriers.pop(carrier.id, None)
        self._gone[carrier.id] = carrier
        while len(self._gone) > _KEPT:
            self._gone.popitem(last=False)

    async def _enter(self, stack: contextlib.AsyncExitStack, ctx: Bracket | None) -> Context:
        """The carrier's Context: the provide site's, with ``ctx`` entered on ``stack``."""
        if ctx is None:
            return self._site  # type: ignore[return-value]
        return await stack.enter_async_context(ctx._aenter(self._site))  # type: ignore[arg-type]

    # --- dispatch --------------------------------------------------------

    async def adispatch(self, term: object, carrier: object = None) -> Handle:
        """Start a run of ``term``; its run handle at once (the run may still be pending).

        With ``carrier``, it runs on that held carrier after the runs queued
        there. Without, it gets a fresh carrier of its own once the pool is
        under its ``limit``.

        Raises:
            PoolClosed: the pool is closed or closing.
            UnknownHandle: ``carrier`` is not a carrier this pool holds.
            CarrierGone: ``carrier`` ended or is ending.
        """
        self._check_open()
        if self.strict:
            term = wire.loads(wire.dumps(term))
        if carrier is not None:
            return self._dispatch_held(term, self._held(carrier, "dispatch"))
        handle = self.ids.run(self.ids.carrier(self.kind, pool=self.name))
        record = self._book.add(handle, state="pending", queue="pool", data=_Ticket(term))
        placed = _Carrier(carrier_of(handle), held=False, ctx=self.ctx)
        placed.run_id = record.id
        self._carriers[placed.id] = placed
        # The task runs in a copy of the provide site's contextvars, not the dispatcher's.
        task = self._vars.run(  # type: ignore[union-attr]
            asyncio.get_running_loop().create_task, self._place(record, placed)
        )
        placed.task = task
        self._tasks[record.id] = task
        task.add_done_callback(functools.partial(self._forget, record.id))
        task.add_done_callback(functools.partial(self._carrier_done, placed, record))
        return dict(handle)  # type: ignore[return-value]

    def _dispatch_held(self, term: object, carrier: _Carrier) -> Handle:
        handle = self.ids.run(carrier.handle)
        self._book.add(handle, state="pending", queue="carrier", data=_Ticket(term))
        carrier.wake.set()
        return dict(handle)  # type: ignore[return-value]

    async def ateleport(self, term: object, carrier: object = None) -> object:
        """Start a run of ``term`` (on ``carrier`` when given) and yield its value.

        Cancelling the caller cancels the run.

        Raises:
            Cancelled: someone else's ``cancel`` ended the run.
            CarrierGone: the run never finished: revoked, or its carrier ended.
            Exception: whatever the body raised.
        """
        handle = await self.adispatch(term, carrier)
        tid = str(handle["run"])
        record = self._book.find(tid)
        try:
            status = await self._book.await_(tid)
        except asyncio.CancelledError:
            await self.acancel(tid)
            raise
        ticket: _Ticket = record.data  # type: ignore[union-attr, assignment]
        if status.error is not None and status.exit != "cancelled":
            raise status.error
        if ticket.returned:
            return ticket.value
        where = carrier_of(handle)
        if status.exit == "cancelled":
            raise Cancelled(
                f"task pool {self.name}: run {tid} was cancelled", handle=where, run=tid
            )
        gone = self._find_carrier(str(where["carrier"]))
        cause = gone.cause if gone is not None and gone.cause else "stopped"
        msg = f"task pool {self.name}: run {tid} ended {status.exit} before it returned"
        raise CarrierGone(msg, handle=where, cause=cause)

    async def _place(self, record: RunRecord, carrier: _Carrier) -> None:
        """A placed run's carrier: wait for a slot, enter the ctx, run, tear the ctx down."""
        slots = self._slots
        holding = False
        tid = record.id
        try:
            if slots is not None:
                await slots.acquire()
                holding = True
            if not self._book.start(tid):
                return  # revoked while it waited
            carrier.state, carrier.started_at = "running", time.time()
            async with contextlib.AsyncExitStack() as stack:
                try:
                    base = await self._enter(stack, carrier.ctx)
                except Exception as exc:
                    log.warning("task pool %s: run %s ctx failed: %r", self.name, tid, exc)
                    carrier.cause = "init_failed"
                    self._book.end(tid, error=exc, cause="init_failed")
                    return
                await self._eval(record, base, carrier)
        finally:
            if holding:
                slots.release()  # type: ignore[union-attr]
            self._end_unasked(record)
            self._carrier_ended(carrier, carrier.cause or "stopped")

    async def _eval(self, record: RunRecord, base: Context, carrier: _Carrier) -> None:
        """Evaluate one run's body in ``base`` and record its exit."""
        from nu.lang.helpers import compile as compile_term
        from nu.lang.helpers.evaluation import aeval

        tid = record.id
        ticket: _Ticket = record.data  # type: ignore[assignment]
        try:
            program = compile_term(ticket.term)  # type: ignore[arg-type]
            value, _ = await aeval(program, bind_signal(base, record.signal))
        except asyncio.CancelledError:
            if record.asked is None:
                # Nobody here asked: the loop or an outer scope is tearing it down.
                self._book.end(tid, cause="crashed")
            else:
                self._book.end(tid)
            raise
        except BaseException as exc:
            status = self._book.end(tid, error=exc)
            carrier.errors.append((tid, exc))
            if status is not None and status.exit == "failed":
                log.warning("task pool %s: run %s failed: %r", self.name, tid, exc)
            if not isinstance(exc, Exception):
                raise
        else:
            ticket.value, ticket.returned = value, True
            self._book.end(tid)

    def _forget(self, tid: str, _task: asyncio.Task) -> None:
        self._tasks.pop(tid, None)

    # --- verbs -----------------------------------------------------------

    async def arevoke(self, run: object) -> bool:
        """Drop a pending run (pool queue or held carrier) so it never starts; False once started."""
        tid = self._own(run, "revoke")
        record = self._book.find(tid)
        if record is None or record.state != "pending":
            return False
        return self._drop(tid, "revoked")

    async def ainterrupt(self, run: object) -> None:
        """Set the run's interrupt flag. Returns at once; no effect once ended."""
        tid = self._own(run, "interrupt")
        self._book.ask(tid, "interrupted")

    async def acancel(self, run: object) -> None:
        """Raise ``CancelledError`` into the body at its next await; a pending run never starts."""
        tid = self._own(run, "cancel")
        record = self._book.ask(tid, "cancelled")
        if record is None:
            return
        if record.state == "pending":
            self._drop(tid, None)
        else:
            self._cancel_task(tid)

    async def astop(self, target: object, grace: float | None = None) -> RunStatus | CarrierStatus:
        """End a run, or a carrier, gracefully within ``grace``; the status then.

        A run: interrupt, cancel at 60% of ``grace``, wait the rest; one that
        swallows the cancel stays ``stopping``. A held carrier: no new runs,
        its queue ``revoked``, its run stopped as above, its ctx torn down.
        A placed run's carrier: its run stopped. The cancel goes out even
        when the caller is cancelled during the wait.
        """
        grace = self.grace if grace is None else float(grace)
        if is_handle(target) and is_carrier(target):  # type: ignore[arg-type]
            return await self._stop_carrier(self._carrier(target, "stop"), grace)
        tid = self._own(target, "stop")
        return await self._stop_run(tid, grace)

    async def _stop_run(self, tid: str, grace: float) -> RunStatus:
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

    async def _stop_carrier(self, carrier: _Carrier, grace: float) -> CarrierStatus:
        if carrier.state == "ended":
            return self._carrier_status(carrier)
        if not carrier.held:
            if carrier.run_id is not None:
                await self._stop_run(carrier.run_id, grace)
            if carrier.task is not None and not carrier.task.done():
                await asyncio.wait({carrier.task}, timeout=grace)
            return self._carrier_status(carrier)
        start = time.monotonic()
        self._begin_stop(carrier)
        task = carrier.task
        try:
            await asyncio.wait({task}, timeout=_POLITE * grace)  # type: ignore[arg-type]
            if not task.done():  # type: ignore[union-attr]
                self._cancel_run(carrier)
                left = max(start + grace - time.monotonic(), 0.0)
                if left > 0:
                    await asyncio.wait({task}, timeout=left)  # type: ignore[arg-type]
        except asyncio.CancelledError:
            self._cancel_run(carrier)
            raise
        return self._carrier_status(carrier)

    def _begin_stop(self, carrier: _Carrier) -> None:
        """A held carrier: take no more runs, revoke its queue, ask its run to stop, wake it."""
        if carrier.ending or carrier.state == "ended":
            return
        carrier.ending = True
        if carrier.state == "running":
            carrier.state = "stopping"
        self._book.revoke_queued(carrier.handle)
        for record in self._book.on(carrier.handle):
            if record.state != "pending":
                self._book.ask(record.id, "interrupted")
                self._book.ask(record.id, "stopped")
        carrier.wake.set()

    def _cancel_run(self, carrier: _Carrier) -> None:
        task = carrier.run_task
        if task is not None and not task.done():
            task.cancel()

    def status(self, target: object) -> RunStatus | CarrierStatus:
        """The run's or carrier's record, alive or ended; a handle another pool issued reads ``probe``."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return type(self).probe(target)  # type: ignore[arg-type]
        if is_handle(target) and is_carrier(target):  # type: ignore[arg-type]
            return self._carrier_status(self._carrier(target, "status"))
        return self._book.status(self._own(target, "status"))

    async def await_exit(
        self, target: object, timeout: float | None = None
    ) -> RunStatus | CarrierStatus:
        """Wait until the run or carrier ended, at most ``timeout``; its status then. Never raises on timeout."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return type(self).probe(target)  # type: ignore[arg-type]
        if is_handle(target) and is_carrier(target):  # type: ignore[arg-type]
            carrier = self._carrier(target, "wait")
            if carrier.task is not None and not carrier.task.done():
                await asyncio.wait({carrier.task}, timeout=timeout)
            return self._carrier_status(carrier)
        return await self._book.await_(self._own(target, "wait"), timeout)

    # --- by handle -------------------------------------------------------

    @classmethod
    def probe(cls, handle: Mapping[str, object]) -> RunStatus | CarrierStatus:
        """What can be said about a tasks handle from outside its pool.

        A carrier and its runs live in their owner's process. When that
        process is gone (same host, ``owner_pid`` no longer exists) a run
        ended ``lost`` and a carrier ended with cause ``parent_died``. When
        it is alive, or on another host, only the owning pool knows:
        ``UnknownHandle``.
        """
        pid = handle.get("owner_pid")
        if handle.get("host") == socket.gethostname() and isinstance(pid, int):
            if not _pid_alive(pid):
                if is_carrier(handle):
                    return CarrierStatus(
                        handle=dict(handle),  # type: ignore[arg-type]
                        state="ended",
                        cause="parent_died",
                    )
                return RunStatus(
                    handle=dict(handle),  # type: ignore[arg-type]
                    state="ended",
                    exit="lost",
                )
        msg = f"{handle.get('run') or handle.get('carrier')}: owned by a task pool elsewhere"
        raise UnknownHandle(msg)

    # --- internals -------------------------------------------------------

    def _check_open(self) -> None:
        if self._closed:
            raise PoolClosed(f"task pool {self.name} is closed", cause="stopped")
        if self._site is None:
            msg = f"task pool {self.name}: not set up; provide it with tasks.pool(...)"
            raise RuntimeError(msg)

    def _own(self, target: object, verb: str) -> str:
        """The run id of ``target``, a run handle this pool issued (or its id)."""
        if isinstance(target, str):
            return target
        if not is_handle(target):
            msg = f"{verb}: {target!r} is not a run handle"
            raise TypeError(msg)
        if is_carrier(target):  # type: ignore[arg-type]
            raise Unsupported(self.kind, verb, f"{verb} takes a run handle, not a carrier handle")
        if not self.owns(target):  # type: ignore[arg-type]
            msg = f"{target['run']}: not issued by this task pool"  # type: ignore[index]
            raise UnknownHandle(msg)
        return str(target["run"])  # type: ignore[index]

    def _find_carrier(self, cid: str) -> _Carrier | None:
        return self._carriers.get(cid) or self._gone.get(cid)

    def _carrier(self, target: object, verb: str) -> _Carrier:
        """The carrier a carrier handle of this pool names, live or ended."""
        if not self.owns(target):  # type: ignore[arg-type]
            msg = f"{target['carrier']}: not issued by this task pool"  # type: ignore[index]
            raise UnknownHandle(msg)
        cid = str(target["carrier"])  # type: ignore[index]
        found = self._find_carrier(cid)
        if found is None:
            msg = f"{verb}: {cid} is not a carrier of task pool {self.name}"
            raise UnknownHandle(msg)
        return found

    def _held(self, target: object, verb: str) -> _Carrier:
        """A live held carrier to send a run to."""
        if not is_handle(target) or not is_carrier(target):  # type: ignore[arg-type]
            raise Unsupported(self.kind, verb, "carrier= takes a carrier handle, not a run handle")
        carrier = self._carrier(target, verb)
        if not carrier.held:
            msg = (
                f"{verb}: {carrier.id} carries one placed run; launch a carrier to send runs to it"
            )
            raise UnknownHandle(msg)
        if carrier.ending or carrier.state == "ended":
            msg = f"task pool {self.name}: carrier {carrier.id} is gone"
            raise CarrierGone(msg, handle=carrier.handle, cause=carrier.cause or "stopped")
        return carrier

    def _carrier_status(self, carrier: _Carrier) -> CarrierStatus:
        run, queued = self._book.carrier_view(carrier.handle)
        return CarrierStatus(
            handle=dict(carrier.handle),  # type: ignore[arg-type]
            state=carrier.state,
            cause=carrier.cause if carrier.state == "ended" else None,
            run=run,  # type: ignore[arg-type]
            queued=queued,  # type: ignore[arg-type]
            errors=tuple(carrier.errors),
            started_at=carrier.started_at,
            ended_at=carrier.ended_at,
        )

    def _on_held(self, record: RunRecord) -> bool:
        found = self._carriers.get(record.carrier or "")
        return found is not None and found.held

    def _live(self, tid: str) -> bool:
        record = self._book.find(tid)
        return record is not None and record.state != "ended"

    def _drop(self, tid: str, how: str | None) -> bool:
        """End a pending run before it starts (exit ``how``, else the verb asked) and cancel its waiter."""
        status = self._book.end(tid, exit=how) if how else self._book.end(tid)
        task = self._tasks.get(tid)
        if task is not None:
            task.cancel()
        return status is not None

    def _cancel_task(self, tid: str) -> None:
        task = self._tasks.get(tid)
        if task is not None and not task.done():
            task.cancel()


def _resolve(fut: asyncio.Future | None, value: object) -> None:
    if fut is not None and not fut.done():
        fut.set_result(value)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
