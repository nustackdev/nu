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
``grace``. A thread has nothing to escalate to, so a body still going then
stays ``stopping`` until it ends by itself, and the status never says it
ended while its thread runs. On a held carrier, ``stop`` also takes no more
runs and revokes its queue; its ctx comes down once its run is over. Only
the pool's close lets go of a thread still running, recorded ``lost`` with
a warning. No ``cancel`` or ``kill``: Python cannot safely raise into
another thread (an async exception lands at an arbitrary bytecode and skips
the ``finally`` of C code), and a thread cannot be killed.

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
import functools
import logging
import threading
import time
from typing import TYPE_CHECKING, ClassVar

from nu.lang import wire
from nu.lang.attributes import Attr
from nustd.pool.fabric import (
    CarrierBook,
    CarrierGone,
    CarrierHandle,
    CarrierRecord,
    CarrierStatus,
    Flag,
    Ids,
    PoolClosed,
    PoolError,
    PoolFabric,
    RunBook,
    RunHandle,
    RunStatus,
    UnknownHandle,
    Unsupported,
    astop_run,
    bind_signal,
    carrier_of,
    probe_owner,
    stop_run,
)


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.engine import Program
    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.pool.fabric import Handle, RunRecord


__all__ = ["ThreadPool"]


log = logging.getLogger("nustd.pool.pools.threads")

# How many ended carriers stay readable.
_KEPT = 1024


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


class _Carrier(CarrierRecord):
    """One carrier: a held thread, or the carrier of its own a pool-placed run gets.

    Fields change under the pool's lock. ``ready`` resolves once it is up
    (its ctx entered); ``gone`` is set once it ended and its ctx came down.
    """

    __slots__ = ("cond", "ctx", "ending", "gone", "queue", "ready")

    def __init__(
        self,
        handle: CarrierHandle,
        ctx: Bracket | None,
        lock: threading.Lock,
        *,
        held: bool,
    ) -> None:
        super().__init__(handle, held=held)
        self.ctx = ctx
        self.queue: collections.deque[_Item] = collections.deque()  # held only
        self.ending = False  # held only: asked to stop, takes no more runs
        self.cond = threading.Condition(lock)
        self.ready: concurrent.futures.Future = concurrent.futures.Future()
        self.gone = Flag()


class ThreadPool(PoolFabric):
    """Runs dispatched bodies on daemon threads of this process.

    Args:
        name: the pool's name; pool threads are named ``nu:{name}-t{n}``,
            held carriers ``nu:{name}-c{n}``.
        limit: the most pool-placed runs (each on a carrier of its own)
            running at once. Runs past it wait in the pool queue, ``pending``
            and revocable. Held carriers do not count: each has its thread.
        grace: how long ``stop`` and the close wait for running runs after
            they interrupt them. ``stop`` then returns what is left still
            ``stopping``; the close abandons it, recorded ``lost``.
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
        self.ids = Ids()
        self._book = RunBook()
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)  # the pool queue
        self._queue: collections.deque[_Item] = collections.deque()
        self._threads: set[threading.Thread] = set()
        self._idle = 0  # pool threads not running a body (waiting, or just started)
        self._held_count = 0
        self._carriers: CarrierBook[_Carrier] = CarrierBook(self._book, kept=_KEPT)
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
        try:
            for carrier in self._live_carriers():
                carrier.gone.wait(max(deadline - time.monotonic(), 0.0))
        finally:  # also when the wait is cut (Ctrl+C): what still runs is recorded
            self._abandon()

    async def acleanup(self) -> None:
        """Async ``cleanup``: the waits are awaits on the loop, no thread held."""
        deadline = self._close()
        try:
            for carrier in self._live_carriers():
                await carrier.gone.await_(max(deadline - time.monotonic(), 0.0))
        finally:  # also when the wait is cancelled: what still runs is recorded
            self._abandon()

    def _close(self) -> float:
        """Refuse new work, revoke both queues, interrupt what runs; the deadline for the wait."""
        deadline = time.monotonic() + self.grace
        with self._lock:
            self._closed = True
            # The carriers of their own the runs in the pool queue were to get.
            unplaced = [self._carriers.get(str(item.handle["carrier"])) for item in self._queue]
            self._queue.clear()
            for carrier in self._carriers.live():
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

    def _launch(self, ctx: Bracket | None) -> CarrierHandle:
        """Start a held carrier (a thread entering ``ctx``, else the pool's); its handle once up.

        Cut while it waits (a ``KeyboardInterrupt``), the carrier is asked to
        stop: nobody is left to take it, so once up it takes nothing, tears
        its ctx down and ends (cause ``stopped``).

        Raises:
            PoolClosed: the pool is closed or closing.
            CarrierGone: its ctx failed to enter (cause ``init_failed``).
        """
        carrier = self._provision(ctx)
        try:
            carrier.ready.result()
        except BaseException:
            self._begin_stop(carrier)
            raise
        return carrier.handle.copy()

    async def _alaunch(self, ctx: Bracket | None) -> CarrierHandle:
        """Async ``launch``: waits for the carrier on the loop. Cancelled, the carrier is asked to stop."""
        carrier = self._provision(ctx)
        try:
            await asyncio.wrap_future(carrier.ready)
        except BaseException:
            self._begin_stop(carrier)
            raise
        return carrier.handle.copy()

    def carriers(self) -> list[CarrierHandle]:
        """The live held carriers that are up. Carriers the pool placed for its own runs are never listed."""
        with self._lock:
            return [
                c.handle.copy() for c in self._carriers.held() if c.state in ("running", "stopping")
            ]

    def _provision(self, ctx: Bracket | None) -> _Carrier:
        """Start a held carrier's thread and register it."""
        bracket = ctx if ctx is not None else self.ctx
        handle = self.ids.carrier(self.kind, pool=self.name)
        carrier = _Carrier(handle, bracket, self._lock, held=True)
        cvars = contextvars.copy_context()
        with self._lock:
            if self._closed:
                msg = f"the thread pool {self.name!r} is closed"
                raise PoolClosed(msg, cause="stopped")
            thread = threading.Thread(
                target=cvars.run,
                args=(self._hold, carrier),
                name=f"nu:{self.name}-c{self._held_count}",
                daemon=True,
            )
            thread.start()  # first: a start the OS refuses leaves nothing registered
            self._carriers.add(carrier)
            self._held_count += 1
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
            # Ended before the launcher hears of it, so it reads the carrier ended.
            self._end_carrier(carrier, "init_failed", error=gone)
            return
        with self._lock:
            if carrier.state != "ended":  # the close may have abandoned it while it entered
                carrier.state = "stopping" if carrier.ending else "running"
                carrier.started_at = time.time()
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

    def _end_carrier(self, carrier: _Carrier, cause: str, error: CarrierGone | None = None) -> None:
        """Mark a carrier ended (idempotent): its runs end by ``cause``, its queued ones ``revoked``.

        A launch still waiting hears ``error`` when given, else a ``CarrierGone`` by ``cause``.
        """
        with self._lock:
            carrier.queue.clear()
            ended = self._carriers.end(carrier, cause) is not None
        if error is None:
            error = CarrierGone(f"{carrier.id} ended ({cause})", handle=carrier.handle, cause=cause)
        _settle(carrier.ready, error)
        if ended:
            carrier.gone.set()

    def _live_carriers(self) -> list[_Carrier]:
        return self._carriers.live()

    # --- runs -----------------------------------------------------------------

    def _dispatch(self, term: object, carrier: CarrierHandle | None) -> RunHandle:
        """Queue ``term`` as a run; its handle at once (the run may still be pending).

        With ``carrier`` (a held carrier's handle) it waits on that carrier
        behind the runs sent before it. Without, it gets a carrier of its
        own and waits in the pool queue while ``limit`` runs are running.

        Raises:
            Unsupported: ``term`` is async-only, or ``carrier`` is a run handle.
            UnknownHandle: ``carrier`` is not a held carrier of this pool.
            CarrierGone: ``carrier`` has ended or was asked to stop.
            PoolClosed: the pool is closed or closing.
        """
        return self._submit(term, carrier, keep=False)[0].handle

    async def _adispatch(self, term: object, carrier: CarrierHandle | None) -> RunHandle:
        """Async ``dispatch``. Never blocks the loop: a queue put."""
        return self._submit(term, carrier, keep=False)[0].handle

    def _teleport(self, term: object, carrier: CarrierHandle | None) -> object:
        """Run ``term`` (on ``carrier`` when given) and block until its value.

        Cut while it waits (a ``KeyboardInterrupt``), it revokes the run, or
        interrupts it once started.

        Raises:
            Exception: what the body raised.
            CarrierGone: the run was revoked or lost (the pool closed under it).
        """
        record, on = self._submit(term, carrier, keep=True)
        handle = record.handle
        try:
            status = self._book.wait(record)
        except BaseException:
            # Ended already: nothing to stop, and its record may have left the history.
            with contextlib.suppress(UnknownHandle):
                if not record.done.is_set() and not self._revoke(handle):
                    self._book.ask(handle, "interrupted")
            raise
        return self._value(status, record, on)

    async def _ateleport(self, term: object, carrier: CarrierHandle | None) -> object:
        """Async ``teleport``: waits on the loop. Cancelled, it revokes the run, or interrupts it once started."""
        record, on = self._submit(term, carrier, keep=True)
        handle = record.handle
        try:
            status = await self._book.await_(record)
        except asyncio.CancelledError:
            # Ended already: nothing to stop, and its record may have left the history.
            with contextlib.suppress(UnknownHandle):
                if not record.done.is_set() and not self._revoke(handle):
                    self._book.ask(handle, "interrupted")
            raise
        return self._value(status, record, on)

    def _submit(
        self, term: object, carrier: CarrierHandle | None, *, keep: bool
    ) -> tuple[RunRecord, _Carrier]:
        """Book and queue a run; its record and its carrier, which a teleport holds to read its end."""
        held = None if carrier is None else self._held(carrier)
        if self.strict:
            term = wire.loads(wire.dumps(term))
        program = self._compile(term)
        cvars = contextvars.copy_context()
        if held is not None:
            handle = self.ids.run(held.handle)
            item = _Item(handle, program, cvars, keep)
            with self._lock:
                self._refuse_closed()
                if held.ending or held.state == "ended":  # under the lock a stop takes
                    msg = f"{held.id} is ending or has ended"
                    raise CarrierGone(msg, handle=held.handle, cause=held.cause or "stopped")
                record = self._book.add(handle, state="pending", queue="carrier", data=item)
                held.queue.append(item)
                held.cond.notify()
            return record, held
        own = _Carrier(
            self.ids.carrier(self.kind, pool=self.name), self.ctx, self._lock, held=False
        )
        handle = self.ids.run(own.handle)
        item = _Item(handle, program, cvars, keep)
        with self._lock:
            self._refuse_closed()
            # Before the run is booked: a start the OS refuses raises here, and leaves no run.
            if self._idle <= len(self._queue) and len(self._threads) < self.limit:
                self._spawn()
            self._carriers.add(own)
            record = self._book.add(handle, state="pending", queue="pool", data=item)
            self._queue.append(item)
            self._cond.notify()
        return record, own

    def _refuse_closed(self) -> None:
        """Raise ``PoolClosed`` once closing. Called under the lock."""
        if self._closed:
            msg = f"the thread pool {self.name!r} is closed"
            raise PoolClosed(msg, cause="stopped")

    def _held(self, carrier: CarrierHandle) -> _Carrier:
        """The live held carrier a ``carrier=`` handle names.

        Raises:
            UnknownHandle: not a carrier of this pool.
            PoolError: a carrier the pool placed for one run of its own.
            CarrierGone: it has ended.
        """
        cid = carrier.id
        with self._lock:
            self._refuse_closed()
            found = self._carriers.find(cid)
        if found is None:
            raise UnknownHandle(f"{cid} is not a carrier of this thread pool")
        if not found.held:
            msg = (
                f"carrier {cid} was placed by the pool for one run of its own; "
                "launch a carrier to send it runs"
            )
            raise PoolError(msg)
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
        thread.start()  # counted only once started: a failed start costs no slot
        self._threads.add(thread)
        self._idle += 1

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
                self._idle += 1

    def _carry(self, carrier: _Carrier, item: _Item) -> None:
        """A pool-placed run's carrier: enter its ctx, run it, tear down, end."""
        stack = contextlib.ExitStack()
        try:
            base = self._enter(stack, carrier.ctx)
        except BaseException as exc:
            log.warning("%s: carrier %s failed to enter its ctx: %r", self.name, carrier.id, exc)
            with self._lock:
                if carrier.state != "ended":  # not one the close already let go
                    carrier.cause = "init_failed"  # before the run ends: its teleport reads it then
            self._book.end(item.handle, error=exc, cause="init_failed")
            self._end_carrier(carrier, "init_failed")
            return
        with self._lock:
            if carrier.state != "ended":  # the close may have abandoned it while it entered
                carrier.state = "running"
                carrier.started_at = time.time()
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

    def _value(self, status: RunStatus, record: RunRecord, carrier: _Carrier) -> object:
        """A teleport's value from its ended run: the value, what it raised, or ``CarrierGone``.

        Read off the record and carrier the teleport holds, never by id: the
        bounded history may have dropped them by now.
        """
        item: _Item = record.data  # type: ignore[assignment]
        value, item.value = item.value, None
        if status.exit in ("revoked", "lost"):
            # A revoked run ends before its carrier, which may go later or stay up: let go.
            with self._lock:
                cause = carrier.cause or "stopped"
            msg = f"run {status.id} ended {status.exit}"
            raise CarrierGone(msg, handle=carrier_of(status.handle), cause=cause)
        if status.error is not None:
            raise status.error
        return value

    # --- verbs ----------------------------------------------------------------

    def _revoke(self, run: RunHandle) -> bool:
        """Drop a pending run, in the pool queue or on a held carrier, so it never starts (exit ``revoked``).

        False once started or ended.
        """
        record = self._record(run)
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

    async def _arevoke(self, run: RunHandle) -> bool:
        """Async ``revoke``."""
        return self._revoke(run)

    def _interrupt(self, run: RunHandle) -> None:
        """Set the run's interrupt flag; the body decides. No effect once ended."""
        record = self._record(run)
        self._book.ask(record.handle, "interrupted")

    async def _ainterrupt(self, run: RunHandle) -> None:
        """Async ``interrupt``."""
        self._interrupt(run)

    def _stop(self, target: Handle, grace: float | None) -> RunStatus | CarrierStatus:
        """End a run or a held carrier cooperatively within ``grace``; the status after.

        A run: a pending one ends ``revoked``; a running one is interrupted
        and waited for. One that ends within ``grace`` exits ``stopped``;
        one still going then is returned still ``stopping``, and stays so
        until its body ends by itself (exit ``stopped``). A held carrier: it
        takes no more runs, its queue ends ``revoked``, its run is stopped
        as above and its ctx comes down once that run is over (cause
        ``stopped``); until then it reads ``stopping``.
        """
        budget = self.grace if grace is None else float(grace)
        if isinstance(target, CarrierHandle):
            carrier = self._begin_stop(self._carrier(target))
            carrier.gone.wait(budget)
            return self._carrier_status(carrier)
        record = self._begin_stop_run(target)
        if record is not None:
            stop_run(self._book, record.handle, budget, interrupt=self._asker(record), cancel=None)
        return self._record(target).snapshot()

    async def _astop(self, target: Handle, grace: float | None) -> RunStatus | CarrierStatus:
        """Async ``stop``: the waits are awaits on the loop, no thread held."""
        budget = self.grace if grace is None else float(grace)
        if isinstance(target, CarrierHandle):
            carrier = self._begin_stop(self._carrier(target))
            await carrier.gone.await_(budget)
            return self._carrier_status(carrier)
        record = self._begin_stop_run(target)
        if record is not None:
            await astop_run(
                self._book, record.handle, budget, interrupt=self._asker(record), cancel=None
            )
        return self._record(target).snapshot()

    def _begin_stop_run(self, run: Handle) -> RunRecord | None:
        """Revoke a pending run, or ask a running one to stop; its record when there is a wait."""
        record = self._record(run)
        if record.state == "ended" or self._revoke(record.handle):
            return None
        self._book.ask(record.handle, "stopped")
        self._asker(record)()
        return record

    def _asker(self, record: RunRecord) -> Callable[[], object]:
        """The interrupt the stop sequence sends: the run's flag."""
        return functools.partial(self._book.ask, record.handle, "interrupted")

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

    def _status(self, target: Handle) -> RunStatus | CarrierStatus:
        """The run's or carrier's record, alive or ended."""
        if isinstance(target, CarrierHandle):
            return self._carrier_status(self._carrier(target))
        return self._record(target).snapshot()

    def _wait(self, target: Handle, timeout: float | None) -> RunStatus | CarrierStatus:
        """Block until the run or carrier ends, at most ``timeout``; its status then."""
        if isinstance(target, CarrierHandle):
            carrier = self._carrier(target)
            carrier.gone.wait(timeout)
            return self._carrier_status(carrier)
        return self._book.wait(self._record(target).handle, timeout)

    async def _await_exit(self, target: Handle, timeout: float | None) -> RunStatus | CarrierStatus:
        """Wait on the loop until the run or carrier ends, at most ``timeout``; its status then."""
        if isinstance(target, CarrierHandle):
            carrier = self._carrier(target)
            await carrier.gone.await_(timeout)
            return self._carrier_status(carrier)
        return await self._book.await_(self._record(target).handle, timeout)

    def _record(self, target: Handle) -> RunRecord:
        """The record of a run handle this pool issued, live or ended.

        Raises:
            UnknownHandle: its record is gone, or its keys name another
                carrier than the one it ran on.
        """
        record = self._book.find(target)
        if record is None or record.carrier != str(target["carrier"]):
            raise UnknownHandle(target.id)
        return record

    def _carrier(self, target: CarrierHandle) -> _Carrier:
        """The carrier (live or ended) a carrier handle this pool issued names."""
        found = self._carriers.find(target.id)
        if found is None:
            raise UnknownHandle(target.id)
        return found

    def _carrier_status(self, carrier: _Carrier) -> CarrierStatus:
        with self._lock:
            return carrier.status(self._book)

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
        return probe_owner(handle)


def _settle(fut: concurrent.futures.Future, error: BaseException | None = None) -> None:
    """Resolve ``fut`` (with ``error`` when given) unless it already is."""
    with contextlib.suppress(concurrent.futures.InvalidStateError):
        if error is None:
            fut.set_result(None)
        else:
            fut.set_exception(error)
