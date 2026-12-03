"""``TaskSignal``: the cooperative interrupt flag, one per task.

Whichever executor runs a task binds a fresh signal in that task's own frame
(``ctx.bind(TaskSignal, sig)``) before the body runs. ``interrupt`` sets it;
the body reads it with ``interrupted()`` or waits on it with
``until_interrupted()``, and decides what to do. Nothing is raised into the
body.

The nearest bound signal wins, so a nested executor's tasks each see their
own, and an interrupt never leaks into or out of a nested executor. Outside
any executor task nothing is bound: ``interrupted()`` is False and
``until_interrupted()`` never returns, so a body behaves the same run bare
or dispatched.

Setting is safe from any thread. A waiter on a loop is woken through that
loop's ``call_soon_threadsafe``; a waiter on a thread through a
``threading.Event``.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from nu.lang.runtime import Context


__all__ = ["TaskSignal", "bind_signal", "signal_of"]


class TaskSignal:
    """One task's interrupt flag.

    Attributes:
        asked_at: wall clock time of the first interrupt, None until then.
    """

    __slots__ = ("_event", "_lock", "_waiters", "asked_at")

    def __init__(self) -> None:
        self.asked_at: float | None = None
        self._event = threading.Event()
        self._lock = threading.Lock()
        # Futures on some loop, each resolved through that loop when set.
        self._waiters: list[tuple[asyncio.AbstractEventLoop, asyncio.Future]] = []

    def set(self) -> bool:
        """Raise the flag. Safe from any thread; True the first time, False after."""
        with self._lock:
            if self._event.is_set():
                return False
            self.asked_at = time.time()
            self._event.set()
            waiters, self._waiters = self._waiters, []
        for loop, fut in waiters:
            with contextlib.suppress(RuntimeError):  # that loop is closed already
                loop.call_soon_threadsafe(_resolve, fut)
        return True

    def is_set(self) -> bool:
        """Whether an interrupt was asked."""
        return self._event.is_set()

    def wait(self, timeout: float | None = None) -> bool:
        """Block the calling thread until set, at most ``timeout``; whether it is set."""
        return self._event.wait(timeout)

    async def await_(self) -> None:
        """Wait on the running loop until set. Cancelling the await just drops the waiter."""
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        with self._lock:
            if self._event.is_set():
                return
            self._waiters.append((loop, fut))
        try:
            await fut
        finally:
            with self._lock:
                self._waiters = [w for w in self._waiters if w[1] is not fut]


def _resolve(fut: asyncio.Future) -> None:
    if not fut.done():
        fut.set_result(None)


def bind_signal(ctx: Context, sig: TaskSignal) -> Context:
    """``ctx`` with ``sig`` bound as the nearest task signal."""
    return ctx.bind(TaskSignal, sig)


def signal_of(ctx: Context) -> TaskSignal | None:
    """The nearest task signal bound on ``ctx``, None outside any executor task."""
    if ctx is None or not ctx.has(TaskSignal):
        return None
    return ctx.get(TaskSignal)
