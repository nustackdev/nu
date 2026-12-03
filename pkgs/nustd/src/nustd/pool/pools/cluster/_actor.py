"""``_Actor``: the Ray actor one ``ActorPool`` carrier is.

The in-actor half of a cluster carrier. The pool on the driver creates one per
carrier, tells it to build its Context from the carrier's ``ctx``, then sends it
runs by job id, one at a time (the queue is the driver's). Every method is async, so Ray runs them concurrently on the actor's
loop (an async actor's ``max_concurrency`` is 1000 by default): an
``interrupt`` or a ``cancel`` gets in while a body runs, unless that body holds
the loop in sync code, and then only a kill (``ray.kill``) reaches it.

Methods, called by the pool:

- ``start(ctx)``: enter the ``ctx`` bracket on a fresh Context and keep it
  open until ``shutdown``. Returns ``("ready", info)`` or ``("failed", exc)``.
- ``execute(job, term)``: a teleport. Runs the term and returns
  ``("ok", value)``, ``("err", exc)`` or ``("cancelled", None)`` when a
  ``cancel`` ended it. A ``ray.cancel`` of the call itself cancels the body
  and goes on up as Ray's own cancel.
- ``dispatch(job, term)``: puts the job on the books with its own
  ``RunSignal``, starts it, and returns ``"ack"`` before the body's first
  step. The body runs on, detached from the call.
- ``join(job)``: waits for a dispatched job's end and returns
  ``("done", None)``, ``("err", exc)`` or ``("cancelled", None)``.
- ``interrupt(job | None)``: set one job's signal, or every job's.
- ``cancel(job | None)``: cancel one job's body, or every job's.
- ``shutdown(deadline)``: cancel every job, wait for them until ``deadline``
  (wall clock), then tear the ctx bracket down.
- ``watch()``: never returns. It fails with Ray's actor error once the actor
  is gone, which is how the pool learns of an end it did not ask for.

Errors come back as values, not raised, so the driver gets the body's own
exception rather than Ray's wrapper. One that would not survive the trip is
replaced by a ``RuntimeError`` naming it.

The class is plain here; ``actor_class()`` makes it a Ray actor on first use,
so importing this module never imports ray.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import os
import socket
import time
from typing import TYPE_CHECKING

from nustd.pool.signal import RunSignal, bind_signal


if TYPE_CHECKING:
    from nu.lang import Bracket
    from nu.lang.runtime import Context


__all__ = ["actor_class"]


def _portable(exc: BaseException) -> BaseException:
    """``exc`` if it survives a wire round trip, else a flat stand-in."""
    from nu.lang import wire

    try:
        wire.loads(wire.dumps(exc))
    except Exception:
        return RuntimeError(f"{type(exc).__name__}: {exc}")
    return exc


class _Actor:
    """One cluster carrier: a Context built from its ``ctx``, and the jobs running against it."""

    def __init__(self) -> None:
        self._ctx: Context | None = None
        self._stack: contextlib.AsyncExitStack | None = None
        # Running jobs (teleports and dispatches), by job id.
        self._jobs: dict[int, asyncio.Task] = {}
        # Each job's interrupt flag, by job id.
        self._signals: dict[int, RunSignal] = {}
        # Jobs a ``cancel`` was asked for, so their end reads ``cancelled``.
        self._cancelled: set[int] = set()
        # Dispatched jobs that ended before anyone joined them: their outcome.
        self._ends: dict[int, tuple[str, object]] = {}
        self._closing = False

    async def start(self, ctx_bracket: Bracket | None) -> tuple[str, object]:
        """Build the Context from the ``ctx`` bracket; ``("ready", info)`` or ``("failed", exc)``."""
        import ray

        from nu.lang.runtime import Context

        stack = contextlib.AsyncExitStack()
        await stack.__aenter__()
        ctx = Context()
        try:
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

    async def _body(self, job: int, term: object, *, detached: bool) -> tuple[str, object]:
        """Run one job to its end and say how it ended. Never raises but for its own cancel."""
        from nu.lang.helpers import aeval
        from nu.lang.helpers import compile as compile_term

        if detached:
            # Let the dispatch call return, and its reply go out, before the
            # body's first step: a body that holds the loop in sync code
            # would otherwise hold the ack too.
            await asyncio.sleep(0)
            await asyncio.sleep(0.001)
        sig = self._signals[job]
        try:
            program = compile_term(term)
            value, _ = await aeval(program, bind_signal(self._ctx, sig))  # type: ignore[arg-type]
        except asyncio.CancelledError:
            if job in self._cancelled or self._closing:
                return "cancelled", None
            raise
        except BaseException as exc:
            return "err", _portable(exc)
        return ("ok", value) if not detached else ("done", None)

    def _open(self, job: int, term: object, *, detached: bool) -> asyncio.Task:
        if self._ctx is None:
            msg = "the actor is not started, or already shut down"
            raise RuntimeError(msg)
        self._signals[job] = RunSignal()
        task = asyncio.get_running_loop().create_task(self._body(job, term, detached=detached))
        self._jobs[job] = task
        task.add_done_callback(functools.partial(self._over, job, detached=detached))
        return task

    def _over(self, job: int, task: asyncio.Task, *, detached: bool) -> None:
        self._jobs.pop(job, None)
        self._signals.pop(job, None)
        self._cancelled.discard(job)
        if not detached:
            return
        if task.cancelled():
            self._ends[job] = ("cancelled", None)
        else:
            self._ends[job] = task.result()

    async def execute(self, job: int, term: object) -> tuple[str, object]:
        """A teleport: run ``term`` and return ``("ok", value)``, ``("err", exc)`` or ``("cancelled", None)``.

        The caller's own cancel (``ray.cancel`` of this call) cancels the body
        and goes on up; a ``cancel`` verb ends it as ``("cancelled", None)``.
        A stream-rooted body returns an async generator, which cannot cross:
        reduce it in the body first.
        """
        task = self._open(job, term, detached=False)
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.done() and not task.cancelled():
                return task.result()
            task.cancel()
            raise

    async def dispatch(self, job: int, term: object) -> str:
        """Put ``job`` on the books, start it, and return ``"ack"`` before its first step."""
        self._open(job, term, detached=True)
        return "ack"

    async def join(self, job: int) -> tuple[str, object]:
        """Wait for dispatched ``job`` to end: ``("done" | "err" | "cancelled", error or None)``."""
        while True:
            end = self._ends.pop(job, None)
            if end is not None:
                return end
            task = self._jobs.get(job)
            if task is None:
                return "cancelled", None
            # The done callback has run once the wait returns.
            await asyncio.wait({task})
            await asyncio.sleep(0)

    # --- ending work ---------------------------------------------------------

    async def interrupt(self, job: int | None) -> None:
        """Set ``job``'s interrupt flag, or every job's. Nothing is raised."""
        sigs = list(self._signals.values()) if job is None else [self._signals.get(job)]
        for sig in sigs:
            if sig is not None:
                sig.set()

    async def cancel(self, job: int | None) -> None:
        """Cancel ``job``'s body, or every job's; each ends ``cancelled``."""
        jobs = list(self._jobs) if job is None else [job]
        for one in jobs:
            task = self._jobs.get(one)
            if task is not None:
                self._cancelled.add(one)
                task.cancel()

    async def shutdown(self, deadline: float) -> None:
        """Cancel every job, wait for them until ``deadline`` (wall clock), tear the ctx down."""
        self._closing = True
        tasks = list(self._jobs.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=max(deadline - time.time(), 0.0))
        if self._stack is not None:
            stack, self._stack = self._stack, None
            with contextlib.suppress(Exception):
                await asyncio.wait_for(
                    stack.__aexit__(None, None, None), max(deadline - time.time(), 0.05)
                )
        self._ctx = None

    async def watch(self) -> None:
        """Never returns; fails with Ray's actor error once the actor is gone."""
        await asyncio.get_running_loop().create_future()


@functools.cache
def actor_class() -> object:
    """``_Actor`` as a Ray actor class, made on first use."""
    import ray

    return ray.remote(_Actor)
