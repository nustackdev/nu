"""ReactLatestEach: per key, a newer change restarts that key's body."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from nu.core.flows.parallel._scheduling import _settle
from nu.engine.structure import Declared
from nu.lang import Control
from nu.lang._stream import aiter_any
from nu.lang.binding import Binding
from nu.lang.sentinels import UNSET, Unset

from .._arms import hashable
from .._body import async_only, drain_body


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang import ListArg
    from nu.lang.runtime import Runtime

__all__ = ["ReactLatestEach"]

_OWNER = "ReactLatestEach"


class ReactLatestEach(Control):
    """Run the body per key, a newer change on a key restarting only that key's run.

    ``ReactLatest`` with one run per key. Binds to the change subscription
    once and starts the body as its own task on every notification. A run
    for that key still going when the next notification lands is cancelled,
    and the fresh run starts once it has fully unwound; runs for other keys
    are not touched, and taking in notifications never waits on an unwind. A
    run that finishes on its own leaves, and the next notification for its
    key starts a fresh one. Never returns on its own; the caller ends it by
    cancelling the surrounding task.

    Args:
        change: the change subscription to wait on.
        body: what to run on every notification: a lambda over the changed
            key, or a tree that reads none. May never finish (a live view per
            key); the next change on that key is what ends it.
        initial: the keys that already exist, read after subscribing: a
            list, or any Nu yielding one. Each gets a run straight away,
            before any notification, so nothing that changes while the flow
            starts is lost. Leave it out to start on notifications only.
            A key read here and the same key notified later are one run
            only when they are equal. Watches notify with the full stored
            path, so pair them with ``view.keys()`` through ``emit=``:
            ``on_children_change(emit=lambda k: k[-1])`` hands on the key
            ``keys()`` reads.

    Notes:
        - Subscribe, then read, then follow. A change that lands while the
          initial read runs may restart a run the read just started; the
          body re-reads the current state, so that costs one extra start.
          A key the read repeats is started once.
        - Rarely a key is delivered twice: a write landing in the startup
          window, or a redis publish retry. That key's run restarts once and
          re-reads, so the result is the same.
        - Keys must be hashable: the runs are kept by key. A key that is not
          raises ``TypeError`` and ends the flow.
        - Notifications for a key that land while its cancelled run is
          unwinding are collapsed into the one restart that is already
          waiting: that restart reads the state after them.
        - Each notification costs the same however many keys run: no pass
          over the other runs or over the backlog.
        - Each run pushes its own frame on the reaction's frames, holding
          its key, values shared by reference. A restarted body never sees a
          frame a cancelled run pushed, runs side by side never see each
          other's, and a frame a run pushes never reaches the caller.
        - An error raised by one key's run, or while it unwinds, ends that
          run only. Each key is its own thing: one failing key must not stop
          the others. The error goes to the event loop's exception handler,
          the key is left without a run, and its next notification starts a
          fresh one. The flow keeps following. This is unlike the other
          flows, which end on an arm error.
        - A failed run is not retried: its key has no run until it is
          notified again. A key from ``initial`` whose run fails at once and
          that never changes again stays without one; that rare miss is
          accepted. A body that must not miss wraps itself in ``Retry``.
        - Nu has no error surface of its own for a run that is not awaited,
          so the error goes to the loop's handler, the asyncio default
          logging it. The caller may set another with
          ``loop.set_exception_handler``.
        - Cancelling the flow cancels and drains every running body before
          the subscription is unbound and closed.
        - Requires an async runtime; the sync path raises ``RuntimeError``.

    Yields:
        Nothing.

    Example:
        A live view per child, started for the children already there and
        redrawn from scratch when one changes. Needs a real substrate behind
        the subscription, so it cannot run standalone::

            ReactLatestEach(
                nu.OnAny(
                    Rows.on_children_change(emit=lambda k: k[-1]),
                    Rows.on_descendants_change("*", "removed_at", emit=lambda k: k[-2]),
                ),
                lambda row: draw(row),
                initial=Rows.keys(),
            )
    """

    _mutates = Declared(value=frozenset(), name="mutates")
    _requires_async = Declared(value=True, name="requires_async")
    _param_slots = Declared(value=frozenset({0, 2}), name="param_slots")

    def __init__(self, change: object, body: object, *, initial: ListArg | Unset = UNSET) -> None:
        body, self._binding = Binding.of_lambda(_OWNER, body, 1)
        super().__init__(change, body, [] if initial is UNSET else initial)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        return async_only(_OWNER)

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        body, initial_t = children[1], children[2]  # [change, body, initial]
        binding = self._binding

        async def athunk(rt: Runtime) -> None:
            loop = asyncio.get_running_loop()
            inbox: asyncio.Queue[object] = asyncio.Queue()
            # The task running each key's arm, and the keys whose arm is
            # still waiting for its cancelled predecessor to unwind.
            arms: dict[object, asyncio.Task] = {}
            unwinding: set[object] = set()

            def on_change(k: object) -> None:
                loop.call_soon_threadsafe(inbox.put_nowait, k)

            async def run(key: object, stale: asyncio.Task | None) -> None:
                if stale is not None:
                    # Wait, not settle: a second cancel would cut into the
                    # stale run's own unwind. Cancelled while waiting (the
                    # flow ending), it still waits, so nothing is left behind.
                    try:
                        await asyncio.wait([stale])
                    except asyncio.CancelledError:
                        await asyncio.wait([stale])
                        raise
                    unwinding.discard(key)
                # Every run is on a frame of its own holding its key.
                await drain_body(rt.on(binding.push(rt.ctx, key)), body)

            def ended(key: object, task: asyncio.Task) -> None:
                if arms.get(key) is task:
                    del arms[key]
                    unwinding.discard(key)
                if task.cancelled() or task.exception() is None:
                    return
                loop.call_exception_handler(
                    {
                        "message": f"{_OWNER}: the run for key {key!r} raised",
                        "exception": task.exception(),
                        "task": task,
                    }
                )

            def follow(key: object) -> None:
                if key in unwinding:
                    return  # the restart already waiting covers it
                stale = arms.get(key)
                if stale is not None and stale.done():
                    stale = None  # ended on its own; its callback settles it
                if stale is not None:
                    stale.cancel()
                    unwinding.add(key)
                task = asyncio.ensure_future(run(key, stale))
                arms[key] = task
                task.add_done_callback(lambda t, k=key: ended(k, t))

            sub = await children[0](rt)
            sub.bind(on_change)
            try:
                started: set[object] = set()
                async for key in aiter_any(await initial_t(rt)):
                    hashable(_OWNER, key)
                    if key not in started:  # a repeat in the read is one run
                        started.add(key)
                        follow(key)
                del started
                while True:
                    key = await inbox.get()
                    hashable(_OWNER, key)
                    follow(key)
            finally:
                await _settle(list(arms.values()))
                sub.unbind(on_change)
                sub.close()

        return athunk
