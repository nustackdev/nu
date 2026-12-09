"""``_Actor``: the Ray actor one ``ActorPool`` carrier is.

The in-actor half of a cluster carrier. The pool on the driver creates one per
carrier, tells it to build its Context from the carrier's ``ctx``, then sends it
runs by run id, one at a time (the queue is the driver's). Every method is async, so Ray runs them concurrently on the actor's
loop (an async actor's ``max_concurrency`` is 1000 by default): an
``interrupt`` or a ``cancel`` gets in while a body runs, unless that body holds
the loop in sync code, and then only a kill (``ray.kill``) reaches it.

Methods, called by the pool:

- ``start(ctx)``: enter the ``ctx`` bracket on a fresh Context and keep it
  open until ``shutdown``. Returns ``("ready", info)`` or ``("failed", exc)``.
- ``execute(rid, term)``: a teleport. Runs the term and returns
  ``("ok", value)``, ``("err", exc)`` or ``("cancelled", None)`` when a
  ``cancel`` ended it. A ``ray.cancel`` of the call itself cancels the body
  and goes on up as Ray's own cancel.
- ``dispatch(rid, term)``: puts the run on the books with its own
  ``RunSignal``, starts it, and returns ``"ack"`` before the body's first
  step. The body runs on, detached from the call.
- ``join(rid)``: waits for a dispatched run's end and returns
  ``("done", None)``, ``("err", exc)`` or ``("cancelled", None)``.
- ``interrupt(rid | None)``: set one run's signal, or every run's.
- ``cancel(rid | None)``: cancel one run's body at its next await, or every
  run's. Never lost to ordering: a cancel for a run not opened yet is kept
  and the run ends ``cancelled`` without a step when it opens, and a run
  cancelled before its first step ends the same way.
- ``shutdown(deadline)``: cancel every run, wait for them until ``deadline``
  (wall clock), then tear the ctx bracket down. Returns False when it had
  to cut a run or the teardown short.
- ``watch()``: never returns. It fails with Ray's actor error once the actor
  is gone, which is how the pool learns of an end it did not ask for.

A ``ctx`` and a term come as themselves, or as pickle bytes (and the Ray
objects they hold) when the driver is on Ray Client, loaded here so one that cannot load fails its own start or
run (as in an mp carrier), never the call: under Ray Client a call argument
that cannot load breaks the client's connection, as Ray's client server
loads it on the way.

Errors come back as values, not raised, so the driver gets the body's own
exception rather than Ray's wrapper. One that would not survive the trip is
replaced by a ``RuntimeError`` naming it. A body that calls ``sys.exit``
ends the actor, as it ends a process carrier: its ctx is torn down, the
process exits, and the pool reads the carrier ``crashed``. One that raises
``KeyboardInterrupt``, or its own cancel, ends cancelled; the driver reads
it ``failed`` with ``Cancelled`` when nobody asked.

The class is plain here; ``actor_class()`` makes it a Ray actor on first use,
so importing this module never imports ray.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import functools
import os
import socket
import time
from typing import TYPE_CHECKING

from nustd.pool.fabric import RunSignal, bind_signal


if TYPE_CHECKING:
    from nu.lang import Bracket
    from nu.lang.runtime import Context


__all__ = ["actor_class"]


# How many cancels for runs not opened yet an actor keeps.
_EARLY = 1024


def _loaded(shipped: object) -> object:
    """A term or a ``ctx`` bracket as the pool sent it; a Ray Client driver's ``(bytes, objects)`` loaded."""
    if not isinstance(shipped, tuple):
        return shipped
    import io
    import pickle

    from nu.engine.collector import paused

    data, objects = shipped

    class _Joined(pickle.Unpickler):
        def persistent_load(self, pid: object) -> object:
            return objects[pid]  # type: ignore[index]

    with paused():
        return _Joined(io.BytesIO(data)).load()


def _portable(exc: BaseException) -> BaseException:
    """``exc`` if it survives a wire round trip, else a flat stand-in."""
    from nu.lang import wire

    try:
        wire.loads(wire.dumps(exc))
    except Exception:
        return RuntimeError(f"{type(exc).__name__}: {exc}")
    return exc


class _Actor:
    """One cluster carrier: a Context built from its ``ctx``, and the runs on it."""

    def __init__(self) -> None:
        self._ctx: Context | None = None
        self._stack: contextlib.AsyncExitStack | None = None
        # Running runs (teleports and dispatches), by run id.
        self._runs: dict[int, asyncio.Task] = {}
        # Each run's interrupt flag, by run id.
        self._signals: dict[int, RunSignal] = {}
        # Runs a ``cancel`` was asked for, so their end reads ``cancelled``.
        self._cancelled: set[int] = set()
        # Runs whose body has taken its first step; before that a cancel is a flag.
        self._started: set[int] = set()
        # Cancels for runs not opened here yet, oldest first, bounded: a run
        # id never repeats, so one that never comes only costs its slot.
        self._early: collections.OrderedDict[int, None] = collections.OrderedDict()
        # Dispatched runs that ended before anyone joined them: their outcome.
        self._ends: dict[int, tuple[str, object]] = {}
        self._closing = False

    async def start(self, shipped: object) -> tuple[str, object]:
        """Build the Context from the ``ctx`` bracket (maybe as bytes); ``("ready", info)`` or ``("failed", exc)``."""
        import ray

        from nu.lang.runtime import Context

        stack = contextlib.AsyncExitStack()
        await stack.__aenter__()
        ctx = Context()
        try:
            ctx_bracket: Bracket | None = _loaded(shipped)  # type: ignore[assignment]
            if ctx_bracket is not None:
                ctx = await stack.enter_async_context(ctx_bracket._aenter(ctx))
        except BaseException as exc:
            with contextlib.suppress(BaseException):
                await stack.__aexit__(None, None, None)
            if isinstance(exc, asyncio.CancelledError):
                raise
            return "failed", _portable(exc)
        self._ctx = ctx
        self._stack = stack
        runtime = ray.get_runtime_context()
        info = {
            "node_id": runtime.get_node_id(),
            "actor_id": runtime.get_actor_id(),
            "pid": os.getpid(),
            "node_host": socket.gethostname(),
            "started_at": time.time(),
        }
        return "ready", info

    # --- running work ------------------------------------------------------

    async def _body(self, rid: int, shipped: object, *, detached: bool) -> tuple[str, object]:
        """Run one run (its term, maybe as bytes) to its end and say how it ended. Never raises but for its own cancel."""
        from nu.lang.helpers import aeval
        from nu.lang.helpers import compile as compile_term

        self._started.add(rid)
        sig = self._signals[rid]
        try:
            if rid in self._cancelled or self._closing:
                return "cancelled", None
            if detached:
                # Let the dispatch call return, and its reply go out, before the
                # body's first step: a body that holds the loop in sync code
                # would otherwise hold the ack too.
                await asyncio.sleep(0)
                await asyncio.sleep(0.001)
            program = compile_term(_loaded(shipped))  # type: ignore[arg-type]
            value, _ = await aeval(program, bind_signal(self._ctx, sig))  # type: ignore[arg-type]
        except asyncio.CancelledError:
            if rid in self._cancelled or self._closing:
                return "cancelled", None
            raise
        except SystemExit as exc:
            await self._exit(exc.code)  # never returns
        except KeyboardInterrupt:
            # As a process carrier reads a body its SIGINT ended: a cancel, asked or not.
            return "cancelled", None
        except BaseException as exc:
            return "err", _portable(exc)
        return ("ok", value) if not detached else ("done", None)

    async def _exit(self, code: object) -> None:
        """A body called ``sys.exit``: the actor exits, as a process carrier does. Never returns.

        The other runs are cancelled and the ctx torn down first. The pool
        reads the end as one it did not ask for: the carrier ``crashed``,
        its run ``lost``. Never raised in the driver.
        """
        self._closing = True
        me = asyncio.current_task()
        for task in list(self._runs.values()):
            if task is not me:
                task.cancel()
        if self._stack is not None:
            stack, self._stack = self._stack, None
            with contextlib.suppress(BaseException):
                await stack.__aexit__(None, None, None)
        os._exit(code if isinstance(code, int) else int(code is not None))

    def _open(self, rid: int, term: object, *, detached: bool) -> asyncio.Task:
        if self._ctx is None:
            msg = "the actor is not started, or already shut down"
            raise RuntimeError(msg)
        self._signals[rid] = RunSignal()
        if self._early.pop(rid, False) is not False:
            self._cancelled.add(rid)  # its cancel came first: it ends without a step
        task = asyncio.get_running_loop().create_task(self._body(rid, term, detached=detached))
        self._runs[rid] = task
        task.add_done_callback(functools.partial(self._over, rid, detached=detached))
        return task

    def _over(self, rid: int, task: asyncio.Task, *, detached: bool) -> None:
        self._runs.pop(rid, None)
        self._signals.pop(rid, None)
        self._cancelled.discard(rid)
        self._started.discard(rid)
        if not detached:
            return
        if task.cancelled():
            self._ends[rid] = ("cancelled", None)
        else:
            self._ends[rid] = task.result()

    async def execute(self, rid: int, term: object) -> tuple[str, object]:
        """A teleport: run ``term`` and return ``("ok", value)``, ``("err", exc)`` or ``("cancelled", None)``.

        The caller's own cancel (``ray.cancel`` of this call) cancels the body
        and goes on up; a ``cancel`` verb ends it as ``("cancelled", None)``.
        A stream-rooted body returns an async generator, which cannot cross:
        reduce it in the body first.
        """
        task = self._open(rid, term, detached=False)
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.done() and not task.cancelled():
                return task.result()
            if task.done():
                # The body raised its own cancel: it ends cancelled, as a dispatch's does.
                return "cancelled", None
            task.cancel()
            raise

    async def dispatch(self, rid: int, term: object) -> str:
        """Put ``rid`` on the books, start it, and return ``"ack"`` before its first step."""
        self._open(rid, term, detached=True)
        return "ack"

    async def join(self, rid: int) -> tuple[str, object]:
        """Wait for dispatched ``rid`` to end: ``("done" | "err" | "cancelled", error or None)``."""
        while True:
            end = self._ends.pop(rid, None)
            if end is not None:
                return end
            task = self._runs.get(rid)
            if task is None:
                return "cancelled", None
            # The done callback has run once the wait returns.
            await asyncio.wait({task})
            await asyncio.sleep(0)

    # --- ending work ---------------------------------------------------------

    async def interrupt(self, rid: int | None) -> None:
        """Set ``rid``'s interrupt flag, or every run's. Nothing is raised."""
        sigs = list(self._signals.values()) if rid is None else [self._signals.get(rid)]
        for sig in sigs:
            if sig is not None:
                sig.set()

    async def cancel(self, rid: int | None) -> None:
        """Cancel ``rid``'s body at its next await, or every run's; each ends ``cancelled``.

        A run whose body has not taken its first step is only flagged: the
        body sees the flag first thing and ends without running. A run not
        opened yet (its ``dispatch`` or ``execute`` call has not reached
        the actor) is remembered, and ends the same way once it opens.
        """
        if rid is not None and rid not in self._runs:
            self._early[rid] = None
            while len(self._early) > _EARLY:
                self._early.popitem(last=False)
            return
        rids = list(self._runs) if rid is None else [rid]
        for one in rids:
            task = self._runs.get(one)
            if task is not None:
                self._cancelled.add(one)
                if one in self._started:
                    task.cancel()

    async def shutdown(self, deadline: float) -> bool:
        """Cancel every run, wait for them until ``deadline`` (wall clock), tear the ctx down.

        Returns whether it ended in order: every run over and the ctx torn
        down by the deadline. False when it had to cut a run or the
        teardown short, so the pool reads the stop as forced (``killed``).
        """
        self._closing = True
        tasks = list(self._runs.values())
        for rid, task in self._runs.items():
            if rid in self._started:
                task.cancel()  # one not started yet sees ``_closing`` first thing
        clean = True
        if tasks:
            _, left = await asyncio.wait(tasks, timeout=max(deadline - time.time(), 0.0))
            clean = not left
        if self._stack is not None:
            stack, self._stack = self._stack, None
            try:
                await asyncio.wait_for(
                    stack.__aexit__(None, None, None), max(deadline - time.time(), 0.05)
                )
            except asyncio.TimeoutError:
                clean = False
            except Exception:  # noqa: S110 - a teardown that raised still ended
                pass
        self._ctx = None
        return clean

    async def watch(self) -> None:
        """Never returns; fails with Ray's actor error once the actor is gone."""
        await asyncio.get_running_loop().create_future()


@functools.cache
def actor_class() -> object:
    """``_Actor`` as a Ray actor class, made on first use."""
    import ray

    return ray.remote(_Actor)
