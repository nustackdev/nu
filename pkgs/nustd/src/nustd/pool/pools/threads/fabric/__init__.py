"""``ThreadPool``: the thread pool's fabric (kind ``"threads"``).

Carriers are threads of this process, each running one run at a time with
the sync runner. Two kinds, as in every pool:

- a run the pool places itself gets a carrier of its own, made at
  ``dispatch``. Up to ``limit`` of them run at once on reused daemon
  threads; the rest wait in the pool queue, ``pending`` and revocable. The
  carrier enters the pool's ``ctx`` before its run and tears it down after,
  then ends.
- a held carrier (``launch``) is a dedicated daemon thread that enters its
  ``ctx`` once, then runs what is sent to it one at a time, in order, from
  its own queue, until the pool closes. Runs sent while it is busy wait on
  it, ``pending`` and revocable.

Each run binds its own ``RunSignal`` on its carrier's Context and runs
inside a copy of the dispatcher's Python contextvars.

Verbs: ``revoke`` (a pending run never starts), a cooperative
``interrupt`` (the body polls ``interrupted()`` or blocks in
``until_interrupted()``), and a cooperative ``stop``: interrupt, wait
``grace``, abandon what is left on its daemon thread, recorded ``lost``,
the way the close does. On a held carrier, ``stop`` also takes no more runs
and revokes its queue; within ``grace`` its ctx comes down. No ``cancel`` or
``kill``: Python cannot safely raise into another thread (an async
exception lands at an arbitrary bytecode and skips the ``finally`` of C
code), and a thread cannot be killed.

Why not ``concurrent.futures.ThreadPoolExecutor``: its threads are joined at
interpreter exit, so one stuck body would hang the host's exit, and a
queued item cannot be taken back.
"""

from __future__ import annotations

import asyncio
import collections
import concurrent.futures
import contextlib
import contextvars
import logging
import os
import socket
import threading
import time
from typing import TYPE_CHECKING, ClassVar

from nu.lang import wire
from nu.lang.attributes import Attr
from nustd.pool.fabric import PoolFabric
from nustd.pool.fabric.book import RunBook
from nustd.pool.fabric.errors import CarrierGone, PoolClosed, UnknownHandle, Unsupported
from nustd.pool.fabric.handle import CarrierHandle, RunHandle, carrier_of, new_ids
from nustd.pool.fabric.records import CarrierStatus, RunStatus
from nustd.pool.fabric.signal import bind_signal


if TYPE_CHECKING:
    from nu.engine import Program
    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.pool.fabric.book import RunRecord
    from nustd.pool.fabric.handle import Handle


__all__ = ["ThreadPool"]


log = logging.getLogger("nustd.pool.pools.threads")

# How many ended carriers stay readable, and how many run errors a carrier keeps.
_KEPT = 1024
_ERRORS = 8


class _Item:
    """One run waiting for its carrier: its handle, its compiled body, the dispatcher's contextvars.

    ``keep`` asks the carrier to keep the body's value (a teleport reads it).
    """

    __slots__ = ("handle", "keep", "program", "value", "vars")

    def __init__(
        self,
        handle: RunHandle,
        program: Program,
        cvars: contextvars.Context,
        keep: bool,
    ) -> None:
        self.handle = handle
        self.program = program
        self.vars = cvars
        self.keep = keep
        self.value: object = None


class _Carrier:
    """One carrier: a held thread, or the carrier of its own a pool-placed run gets.

    Fields change under the pool's lock. ``ready`` resolves once it is up
    (its ctx entered); ``gone`` once it ended and its ctx came down.
    """

    __slots__ = (
        "cause",
        "cond",
        "ctx",
        "ended_at",
        "ending",
        "errors",
        "gone",
        "handle",
        "held",
        "queue",
        "ready",
        "started_at",
        "state",
        "thread",
    )

    def __init__(
        self,
        handle: CarrierHandle,
        ctx: Bracket | None,
        lock: threading.Lock,
        *,
        held: bool,
    ) -> None:
        self.handle = handle
        self.ctx = ctx
        self.held = held
        self.state = "pending"
        self.cause: str | None = None
        self.started_at: float | None = None
        self.ended_at: float | None = None
        self.errors: collections.deque[tuple[str, BaseException]] = collections.deque(
            maxlen=_ERRORS
        )
        self.queue: collections.deque[_Item] = collections.deque()  # held only
        self.ending = False  # held only: asked to stop, takes no more runs
        self.thread: threading.Thread | None = None  # the thread carrying it once up
        self.cond = threading.Condition(lock)
        self.ready: concurrent.futures.Future = concurrent.futures.Future()
        self.gone: concurrent.futures.Future = concurrent.futures.Future()

    @property
    def id(self) -> str:
        return str(self.handle["carrier"])


class ThreadPool(PoolFabric):
    """Runs dispatched bodies on daemon threads of this process.

    Args:
        name: the pool's name; pool threads are named ``nu:{name}-t{n}``,
            held carriers ``nu:{name}-c{n}``.
        limit: the most pool-placed runs (each on a carrier of its own)
            running at once. Runs past it wait in the pool queue, ``pending``
            and revocable. Held carriers do not count: each has its thread.
        grace: how long ``stop`` and the close wait for running runs after
            they interrupt them; what is left is abandoned and recorded
            ``lost``.
        ctx: a bracket every carrier enters for itself on the provide-site
            Context when it comes up and tears down when it ends: once per
            pool-placed run, once per held carrier. ``launch(ctx=...)``
            overrides it for that carrier. Entered on the carrier's thread
            with the sync runner.
        strict: round-trip every body through ``nu.lang.wire`` at dispatch,
            so a body that could not cross to a process fails here too.

    Notes:
        - The base Context of every body is the one the pool was provided
          in, plus its carrier's ctx, plus the shipped args, plus the run's
          own ``RunSignal``. The dispatcher's Nu Context never crosses; its
          Python contextvars do (a copy per run, as ``asyncio.to_thread``).
        - Async-only bodies (a ``Race``, ``Watch``) are refused at dispatch
          with ``Unsupported``: a thread runs the sync runner.
        - No isolation: a crash or OOM takes the host. Fabrics in the base
          Context are used from several threads at once; thread safety is
          the body's business. A held carrier's ctx is used by one thread.
        - Every run verb is non-blocking (a queue put, an event set), so
          the async twins never block the loop. ``launch`` waits for the
          carrier's ctx to be entered.
        - A body's error never raises at the dispatcher: it is kept on the
          run's status (exit ``failed``) and logged at ``nustd.pool.pools.threads``.
    """

    kind: ClassVar[str] = "threads"
    capabilities: ClassVar[frozenset[str]] = frozenset({"revoke", "interrupt", "stop", "sync"})

    def __init__(
        self,
        *,
        name: str = "nu",
        limit: int = 4,
        grace: float = 5.0,
        ctx: Bracket | None = None,
        strict: bool = False,
    ) -> None:
        if limit < 1:
            msg = f"limit must be at least 1, got {limit}"
            raise ValueError(msg)
        self.name = name
        self.limit = limit
        self.grace = grace
        self.ctx = ctx
        self.strict = strict
        self.ids = new_ids()
        self._book = RunBook()
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)  # the pool queue
        self._queue: collections.deque[_Item] = collections.deque()
        self._threads: set[threading.Thread] = set()
        self._idle = 0  # pool threads not running a body (waiting, or just started)
        self._held_count = 0
        self._carriers: dict[str, _Carrier] = {}
        self._ended: collections.OrderedDict[str, _Carrier] = collections.OrderedDict()
        self._closed = False
        self._base: Context | None = None

    def __repr__(self) -> str:
        return f"ThreadPool(name={self.name!r}, limit={self.limit})"

    # --- lifecycle -------------------------------------------------------

    def setup(self, ctx: Context) -> None:
        """Take the provide-site Context as the base every carrier builds on."""
        self._base = ctx

    async def asetup(self, ctx: Context) -> None:
        """Async ``setup``."""
        self._base = ctx

    def cleanup(self) -> None:
        """Close: revoke queued, interrupt running, wait ``grace`` for carriers to end, abandon the rest."""
        deadline = self._close()
        for carrier in self._live_carriers():
            with contextlib.suppress(concurrent.futures.TimeoutError):
                carrier.gone.result(max(deadline - time.monotonic(), 0.0))
        self._abandon()

    async def acleanup(self) -> None:
        """Async ``cleanup``: the waits are awaits on the loop, no thread held."""
        deadline = self._close()
        for carrier in self._live_carriers():
            gone = asyncio.wrap_future(carrier.gone)
            await asyncio.wait({gone}, timeout=max(deadline - time.monotonic(), 0.0))
        self._abandon()

    def _close(self) -> float:
        """Refuse new work, revoke both queues, interrupt what runs; the deadline for the wait."""
        deadline = time.monotonic() + self.grace
        with self._lock:
            self._closed = True
            # The carriers of their own the runs in the pool queue were to get.
            unplaced = [self._carriers.get(str(item.handle["carrier"])) for item in self._queue]
            self._queue.clear()
            for carrier in self._carriers.values():
                carrier.queue.clear()
                carrier.cond.notify_all()
            self._cond.notify_all()
        self._book.revoke_queued()
        for carrier in unplaced:  # their runs never started: the carriers were never up
            if carrier is not None:
                self._end_carrier(carrier, "stopped")
        for record in self._book.live():
            self._book.ask(record.handle, "interrupted")
        return deadline

    def _abandon(self) -> None:
        """Record every run still running past ``grace`` as ``lost``; its daemon thread is left."""
        for record in self._book.live():
            log.warning(
                "%s: run %s still running %.1fs after its interrupt; abandoned on its daemon thread",
                self.name,
                record.handle["run"],
                self.grace,
            )
            self._book.end(record.handle, exit="lost")
        for carrier in self._live_carriers():
            self._end_carrier(carrier, "stopped")

    # --- carriers ------------------------------------------------------------

    def launch(self, ctx: Bracket | None = None) -> CarrierHandle:
        """Start a held carrier (a thread entering ``ctx``, else the pool's); its handle once up.

        Raises:
            PoolClosed: the pool is closed or closing.
            CarrierGone: its ctx failed to enter (cause ``init_failed``).
        """
        carrier = self._provision(ctx)
        carrier.ready.result()
        return carrier.handle.copy()

    async def alaunch(self, ctx: Bracket | None = None) -> CarrierHandle:
        """Async ``launch``: waits for the carrier on the loop."""
        carrier = self._provision(ctx)
        await asyncio.wrap_future(carrier.ready)
        return carrier.handle.copy()

    def carriers(self) -> list[CarrierHandle]:
        """The live held carriers that are up. Carriers the pool placed for its own runs are never listed."""
        with self._lock:
            return [
                c.handle.copy()
                for c in self._carriers.values()
                if c.held and c.state in ("running", "stopping")
            ]

    def _provision(self, ctx: Bracket | None) -> _Carrier:
        """Register a held carrier and start its thread."""
        bracket = ctx if ctx is not None else self.ctx
        handle = self.ids.carrier(self.kind, pool=self.name)
        carrier = _Carrier(handle, bracket, self._lock, held=True)
        cvars = contextvars.copy_context()
        with self._lock:
            if self._closed:
                msg = f"the thread pool {self.name!r} is closed"
                raise PoolClosed(msg, cause="stopped")
            self._carriers[carrier.id] = carrier
            thread = threading.Thread(
                target=cvars.run,
                args=(self._hold, carrier),
                name=f"nu:{self.name}-c{self._held_count}",
                daemon=True,
            )
            self._held_count += 1
        thread.start()
        return carrier

    def _hold(self, carrier: _Carrier) -> None:
        """A held carrier's thread: enter its ctx, run what is sent to it in order, tear down at close."""
        stack = contextlib.ExitStack()
        try:
            base = self._enter(stack, carrier.ctx)
        except BaseException as exc:
            log.warning("%s: carrier %s failed to enter its ctx: %r", self.name, carrier.id, exc)
            gone = CarrierGone(
                f"{carrier.id} failed to enter its ctx: {exc!r}",
                handle=carrier.handle,
                cause="init_failed",
            )
            gone.__cause__ = exc
            _settle(carrier.ready, gone)
            self._end_carrier(carrier, "init_failed")
            return
        with self._lock:
            carrier.state = "stopping" if carrier.ending else "running"
            carrier.started_at = time.time()
            carrier.thread = threading.current_thread()
        _settle(carrier.ready)
        try:
            while True:
                with self._lock:
                    while not carrier.queue and not self._closed and not carrier.ending:
                        carrier.cond.wait()
                    if not carrier.queue or carrier.ending:
                        break
                    item = carrier.queue.popleft()
                    # Under the same lock as revoke, so a run is either revoked or started.
                    started = self._book.start(item.handle)
                if started:
                    item.vars.run(self._run, carrier, item, base)
        finally:
            self._teardown(carrier, stack)
            self._end_carrier(carrier, "stopped")

    def _enter(self, stack: contextlib.ExitStack, bracket: Bracket | None) -> Context:
        """The carrier's Context: the base, with ``bracket`` entered on it when there is one."""
        if bracket is None:
            return self._base  # type: ignore[return-value]
        return stack.enter_context(bracket._enter(self._base))  # type: ignore[arg-type]

    def _teardown(self, carrier: _Carrier, stack: contextlib.ExitStack) -> None:
        try:
            stack.close()
        except BaseException as exc:
            log.warning(
                "%s: carrier %s failed to tear down its ctx: %r", self.name, carrier.id, exc
            )

    def _end_carrier(self, carrier: _Carrier, cause: str) -> None:
        """Mark a carrier ended (idempotent): its runs end by ``cause``, its queued ones ``revoked``."""
        with self._lock:
            if carrier.state == "ended":
                return
            carrier.state = "ended"
            carrier.cause = cause
            carrier.ended_at = time.time()
            carrier.queue.clear()
            self._carriers.pop(carrier.id, None)
            self._ended[carrier.id] = carrier
            while len(self._ended) > _KEPT:
                self._ended.popitem(last=False)
        self._book.end_carrier(carrier.handle, cause=cause)
        _settle(
            carrier.ready,
            CarrierGone(f"{carrier.id} ended ({cause})", handle=carrier.handle, cause=cause),
        )
        _settle(carrier.gone)

    def _live_carriers(self) -> list[_Carrier]:
        with self._lock:
            return list(self._carriers.values())

    # --- runs -----------------------------------------------------------------

    def dispatch(self, term: object, carrier: CarrierHandle | None = None) -> RunHandle:
        """Queue ``term`` as a run; its handle at once (the run may still be pending).

        With ``carrier`` (a held carrier's handle) it waits on that carrier
        behind the runs sent before it. Without, it gets a carrier of its
        own and waits in the pool queue while ``limit`` runs are running.

        Raises:
            Unsupported: ``term`` is async-only, or ``carrier`` is a run handle.
            UnknownHandle: ``carrier`` is not a held carrier of this pool.
            CarrierGone: ``carrier`` has ended.
            PoolClosed: the pool is closed or closing.
        """
        return self._submit(term, carrier, keep=False)

    async def adispatch(self, term: object, carrier: CarrierHandle | None = None) -> RunHandle:
        """Async ``dispatch``. Never blocks the loop: a queue put."""
        return self._submit(term, carrier, keep=False)

    def teleport(self, term: object, carrier: CarrierHandle | None = None) -> object:
        """Run ``term`` (on ``carrier`` when given) and block until its value.

        Raises:
            Exception: what the body raised.
            CarrierGone: the run was revoked or lost (the pool closed under it).
        """
        handle = self._submit(term, carrier, keep=True)
        return self._value(self._book.wait(handle))

    async def ateleport(self, term: object, carrier: CarrierHandle | None = None) -> object:
        """Async ``teleport``: waits on the loop. Cancelled, it revokes the run, or interrupts it once started."""
        handle = self._submit(term, carrier, keep=True)
        try:
            status = await self._book.await_(handle)
        except asyncio.CancelledError:
            if not self.revoke(handle):
                self._book.ask(handle, "interrupted")
            raise
        return self._value(status)

    def _submit(self, term: object, carrier: CarrierHandle | None, *, keep: bool) -> RunHandle:
        held = None if carrier is None else self._held(carrier, "dispatch")
        if self.strict:
            term = wire.loads(wire.dumps(term))
        program = self._compile(term)
        cvars = contextvars.copy_context()
        if held is not None:
            handle = self.ids.run(held.handle)
            item = _Item(handle, program, cvars, keep)
            with self._lock:
                self._refuse_closed()
                if held.state == "ended":
                    raise CarrierGone(f"{held.id} has ended", handle=held.handle, cause=held.cause)
                self._book.add(handle, state="pending", queue="carrier", data=item)
                held.queue.append(item)
                held.cond.notify()
            return handle
        own = _Carrier(
            self.ids.carrier(self.kind, pool=self.name), self.ctx, self._lock, held=False
        )
        handle = self.ids.run(own.handle)
        item = _Item(handle, program, cvars, keep)
        with self._lock:
            self._refuse_closed()
            self._carriers[own.id] = own
            self._book.add(handle, state="pending", queue="pool", data=item)
            self._queue.append(item)
            if self._idle < len(self._queue) and len(self._threads) < self.limit:
                self._spawn()
            self._cond.notify()
        return handle

    def _refuse_closed(self) -> None:
        """Raise ``PoolClosed`` once closing. Called under the lock."""
        if self._closed:
            msg = f"the thread pool {self.name!r} is closed"
            raise PoolClosed(msg, cause="stopped")

    def _held(self, carrier: CarrierHandle, verb: str) -> _Carrier:
        """The live held carrier a ``carrier=`` handle names.

        Raises:
            Unsupported: a run handle.
            UnknownHandle: not a held carrier this pool issued.
            CarrierGone: it has ended.
        """
        if not isinstance(carrier, CarrierHandle):
            raise Unsupported(self.kind, verb, "carrier= takes a carrier handle, not a run handle")
        if not self.owns(carrier):
            raise UnknownHandle(f"not a carrier handle of this thread pool: {carrier!r}")
        cid = carrier.id
        with self._lock:
            self._refuse_closed()
            found = self._carriers.get(cid) or self._ended.get(cid)
        if found is None or not found.held:
            raise UnknownHandle(f"{cid} is not a held carrier of this thread pool")
        if found.state == "ended":
            raise CarrierGone(f"{cid} has ended", handle=found.handle, cause=found.cause)
        return found

    def _compile(self, term: object) -> Program:
        from nu.lang.helpers import compile as compile_term

        program = compile_term(term)
        if program.attrs[Attr.HAS_ASYNC_ONLY_ATOM][0]:
            culprits = sorted(
                {
                    type(t).__name__
                    for nid, t in enumerate(program.terms)
                    if program.attr(program.path_of[nid], Attr.REQUIRES_ASYNC)
                }
            )
            named = ", ".join(culprits) or "an async-only atom"
            reason = f"the body is async-only ({named}); a thread runs the sync runner"
            raise Unsupported(self.kind, "dispatch", reason)
        return program

    def _spawn(self) -> None:
        """Start one more pool thread. Called under the lock."""
        thread = threading.Thread(
            target=self._serve, name=f"nu:{self.name}-t{len(self._threads)}", daemon=True
        )
        self._threads.add(thread)
        self._idle += 1
        thread.start()

    def _serve(self) -> None:
        """A pool thread: carry pool-placed runs in order until the pool closes."""
        me = threading.current_thread()
        while True:
            with self._lock:
                while not self._queue and not self._closed:
                    self._cond.wait()
                if not self._queue:
                    self._idle -= 1
                    self._threads.discard(me)
                    return
                item = self._queue.popleft()
                self._idle -= 1
                # Under the same lock as revoke, so a run is either revoked or started.
                started = self._book.start(item.handle)
                carrier = self._carriers.get(str(item.handle["carrier"]))
            if started and carrier is not None:
                item.vars.run(self._carry, carrier, item)
            with self._lock:
                if me not in self._threads:
                    return  # a stop abandoned its run; another thread took its place
                self._idle += 1

    def _carry(self, carrier: _Carrier, item: _Item) -> None:
        """A pool-placed run's carrier: enter its ctx, run it, tear down, end."""
        stack = contextlib.ExitStack()
        try:
            base = self._enter(stack, carrier.ctx)
        except BaseException as exc:
            log.warning("%s: carrier %s failed to enter its ctx: %r", self.name, carrier.id, exc)
            self._book.end(item.handle, error=exc, cause="init_failed")
            self._end_carrier(carrier, "init_failed")
            return
        with self._lock:
            carrier.state = "running"
            carrier.started_at = time.time()
            carrier.thread = threading.current_thread()
        _settle(carrier.ready)
        try:
            self._run(carrier, item, base)
        finally:
            self._teardown(carrier, stack)
            self._end_carrier(carrier, "stopped")

    def _run(self, carrier: _Carrier, item: _Item, base: Context) -> None:
        from nu.lang.helpers.evaluation import eval as eval_program

        record = self._book.find(item.handle)
        if record is None or record.state == "ended":  # ended meanwhile (close abandoned it)
            return
        ctx = bind_signal(base, record.signal)
        error: BaseException | None = None
        try:
            value, _ = eval_program(item.program, ctx)
            if item.keep:
                item.value = value
        except BaseException as exc:
            error = exc
            log.warning("%s: run %s failed: %r", self.name, item.handle["run"], exc)
            with self._lock:
                carrier.errors.append((str(item.handle["run"]), exc))
        self._book.end(item.handle, error=error)

    def _value(self, status: RunStatus) -> object:
        """A teleport's value from its ended run: the value, what it raised, or ``CarrierGone``."""
        record = self._book.find(status.handle)
        item: _Item | None = None if record is None else record.data  # type: ignore[assignment]
        value = None if item is None else item.value
        if item is not None:
            item.value = None
        if status.exit in ("revoked", "lost"):
            cause = self._carrier_cause(status.handle)
            msg = f"run {status.id} ended {status.exit}"
            raise CarrierGone(msg, handle=carrier_of(status.handle), cause=cause)
        if status.error is not None:
            raise status.error
        return value

    def _carrier_cause(self, handle: RunHandle) -> str | None:
        with self._lock:
            found = self._ended.get(str(handle["carrier"]))
        return None if found is None else found.cause

    # --- verbs ----------------------------------------------------------------

    def revoke(self, run: RunHandle) -> bool:
        """Drop a pending run, in the pool queue or on a held carrier, so it never starts (exit ``revoked``).

        False once started or ended.
        """
        record = self._record(run, "revoke")
        own: _Carrier | None = None
        with self._lock:
            # Under the lock the carriers start runs under, so a run is either revoked or started.
            if not self._book.revoke(record.handle):
                return False
            item = record.data
            carrier = self._carriers.get(str(record.handle["carrier"]))
            if item in self._queue:
                self._queue.remove(item)  # type: ignore[arg-type]
            if carrier is not None:
                if carrier.held:
                    with contextlib.suppress(ValueError):
                        carrier.queue.remove(item)  # type: ignore[arg-type]
                else:
                    own = carrier
        if own is not None:  # a carrier of its own that never came up
            self._end_carrier(own, "stopped")
        return True

    async def arevoke(self, run: RunHandle) -> bool:
        """Async ``revoke``."""
        return self.revoke(run)

    def interrupt(self, run: RunHandle) -> None:
        """Set the run's interrupt flag; the body decides. No effect once ended."""
        record = self._record(run, "interrupt")
        self._book.ask(record.handle, "interrupted")

    async def ainterrupt(self, run: RunHandle) -> None:
        """Async ``interrupt``."""
        self.interrupt(run)

    def stop(self, target: Handle, grace: float | None = None) -> RunStatus | CarrierStatus:
        """End a run or a held carrier cooperatively within ``grace``; the status after.

        A run: a pending one ends ``revoked``; a running one is interrupted
        and waited for, and one still going at ``grace`` is abandoned on its
        daemon thread, recorded ``lost``. A run that ends within ``grace``
        exits ``stopped``. A held carrier: it takes no more runs, its queue
        ends ``revoked``, its run is stopped as above and its ctx comes down
        (cause ``stopped``); what is left at ``grace`` is abandoned the same
        way.
        """
        budget = self.grace if grace is None else float(grace)
        if isinstance(target, CarrierHandle):
            carrier = self._begin_stop(self._carrier(target))
            with contextlib.suppress(concurrent.futures.TimeoutError):
                carrier.gone.result(budget)
            self._let_go(carrier)
            return self._carrier_status(carrier)
        record = self._begin_stop_run(target)
        if record is not None:
            self._book.wait(record.handle, budget)
            self._let_go_run(record)
        return self._record(target, "stop").snapshot()

    async def astop(self, target: Handle, grace: float | None = None) -> RunStatus | CarrierStatus:
        """Async ``stop``: the waits are awaits on the loop, no thread held."""
        budget = self.grace if grace is None else float(grace)
        if isinstance(target, CarrierHandle):
            carrier = self._begin_stop(self._carrier(target))
            await asyncio.wait({asyncio.wrap_future(carrier.gone)}, timeout=budget)
            self._let_go(carrier)
            return self._carrier_status(carrier)
        record = self._begin_stop_run(target)
        if record is not None:
            await self._book.await_(record.handle, budget)
            self._let_go_run(record)
        return self._record(target, "stop").snapshot()

    def _begin_stop_run(self, run: Handle) -> RunRecord | None:
        """Revoke a pending run, or interrupt a running one; its record when there is a wait."""
        record = self._record(run, "stop")
        if record.state == "ended" or self.revoke(record.handle):
            return None
        self._book.ask(record.handle, "interrupted")
        self._book.ask(record.handle, "stopped")
        return record

    def _let_go_run(self, record: RunRecord) -> None:
        """A run still going past its stop's grace: recorded ``lost``, left on its thread.

        A carrier the pool placed for it ends with it and its thread leaves
        the pool's count, so ``limit`` places another.
        """
        if self._book.end(record.handle, exit="lost") is None:
            return
        log.warning(
            "%s: run %s outlived its stop; abandoned on its daemon thread", self.name, record.id
        )
        carrier = self._live(str(record.handle["carrier"]))
        if carrier is None or carrier.held:
            return
        with self._lock:
            self._threads.discard(carrier.thread)  # type: ignore[arg-type]
            if self._queue and len(self._threads) < self.limit:
                self._spawn()
        self._end_carrier(carrier, "stopped")

    def _begin_stop(self, carrier: _Carrier) -> _Carrier:
        """A carrier asked to stop: a held one takes no more runs and revokes its queue; its run is stopped."""
        if not carrier.held:
            for record in self._book.on(carrier.handle):
                self._begin_stop_run(record.handle)
            return carrier
        with self._lock:
            if carrier.state != "ended":
                carrier.ending = True
                if carrier.state == "running":
                    carrier.state = "stopping"
                carrier.queue.clear()
                carrier.cond.notify_all()
        self._book.revoke_queued(carrier.handle)
        for record in self._book.on(carrier.handle):
            self._book.ask(record.handle, "interrupted")
            self._book.ask(record.handle, "stopped")
        return carrier

    def _let_go(self, carrier: _Carrier) -> None:
        """A carrier still up past its stop's grace: its run recorded ``lost``, the carrier ended."""
        if carrier.state == "ended":
            return
        current = self._book.current(carrier.handle)
        if current is not None:
            self._let_go_run(current)
        log.warning(
            "%s: carrier %s outlived its stop; abandoned on its daemon thread",
            self.name,
            carrier.id,
        )
        self._end_carrier(carrier, "stopped")

    def _live(self, cid: str) -> _Carrier | None:
        with self._lock:
            return self._carriers.get(cid)

    def status(self, target: Handle) -> RunStatus | CarrierStatus:
        """The run's or carrier's record, alive or ended. A handle another pool issued is answered by ``probe``."""
        if not self.owns(target):
            return self.probe(target)
        if isinstance(target, CarrierHandle):
            return self._carrier_status(self._carrier(target))
        return self._record(target, "status").snapshot()

    def wait(self, target: Handle, timeout: float | None = None) -> RunStatus | CarrierStatus:
        """Block until the run or carrier ends, at most ``timeout``; its status then. A foreign handle reads ``probe``."""
        if not self.owns(target):
            return self.probe(target)
        if isinstance(target, CarrierHandle):
            carrier = self._carrier(target)
            with contextlib.suppress(concurrent.futures.TimeoutError):
                carrier.gone.result(timeout)
            return self._carrier_status(carrier)
        return self._book.wait(self._record(target, "wait").handle, timeout)

    async def await_exit(
        self, target: Handle, timeout: float | None = None
    ) -> RunStatus | CarrierStatus:
        """Wait on the loop until the run or carrier ends, at most ``timeout``; its status then."""
        if not self.owns(target):
            return self.probe(target)
        if isinstance(target, CarrierHandle):
            carrier = self._carrier(target)
            await asyncio.wait({asyncio.wrap_future(carrier.gone)}, timeout=timeout)
            return self._carrier_status(carrier)
        return await self._book.await_(self._record(target, "wait").handle, timeout)

    def _record(self, target: Handle, verb: str) -> RunRecord:
        """The record of a run handle this pool issued, live or ended.

        Raises:
            Unsupported: a carrier handle.
            UnknownHandle: not a run handle this pool issued, or its keys
                name another carrier than the one it ran on.
        """
        if isinstance(target, CarrierHandle):
            raise Unsupported(self.kind, verb, f"{verb} takes a run handle, not a carrier handle")
        if not isinstance(target, RunHandle):
            raise UnknownHandle(f"not a threads run handle: {target!r}")
        if not self.owns(target):
            raise UnknownHandle(f"{target.id} was issued by another thread pool")
        record = self._book.find(target)
        if record is None or record.carrier != str(target["carrier"]):
            raise UnknownHandle(target.id)
        return record

    def _carrier(self, target: CarrierHandle) -> _Carrier:
        """The carrier (live or ended) a carrier handle this pool issued names."""
        cid = target.id
        with self._lock:
            found = self._carriers.get(cid) or self._ended.get(cid)
        if found is None:
            raise UnknownHandle(cid)
        return found

    def _carrier_status(self, carrier: _Carrier) -> CarrierStatus:
        run, queued = self._book.carrier_view(carrier.handle)
        with self._lock:
            return CarrierStatus(
                handle=carrier.handle.copy(),
                state=carrier.state,
                cause=carrier.cause,
                run=run,
                queued=queued,
                errors=tuple(carrier.errors),
                started_at=carrier.started_at,
                ended_at=carrier.ended_at,
            )

    # --- by handle, no instance -----------------------------------------------

    @classmethod
    def probe(cls, handle: Handle) -> RunStatus | CarrierStatus:
        """What can be said about a threads run or carrier from outside its pool.

        Only that it is ``ended`` when its owner process on this host is
        gone: a run with exit ``lost``, a carrier with cause
        ``parent_died``. While the owner lives (or on another host) its
        state is only in that pool's books.

        Raises:
            UnknownHandle: the owner may still be alive; ask its pool.
        """
        if handle.get("host") == _hostname() and not _pid_alive(handle.get("owner_pid")):
            if isinstance(handle, CarrierHandle):
                return CarrierStatus(handle=handle.copy(), state="ended", cause="parent_died")
            return RunStatus(handle=handle.copy(), state="ended", exit="lost")
        msg = f"{handle.id} is owned by another live thread pool; only it knows the state"
        raise UnknownHandle(msg)


def _settle(fut: concurrent.futures.Future, error: BaseException | None = None) -> None:
    """Resolve ``fut`` (with ``error`` when given) unless it already is."""
    with contextlib.suppress(concurrent.futures.InvalidStateError):
        if error is None:
            fut.set_result(None)
        else:
            fut.set_exception(error)


def _hostname() -> str:
    return socket.gethostname()


def _pid_alive(pid: object) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return True  # cannot tell: assume alive
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
