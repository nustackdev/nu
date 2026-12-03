"""``RunSignal``: the cooperative interrupt flag, one per run.

Whichever pool runs a run binds a fresh signal in that run's own frame
(``ctx.bind(RunSignal, sig)``) before the body runs. ``interrupt`` sets it;
the body reads it with ``interrupted()`` or waits on it with
``until_interrupted()``, and decides what to do. Nothing is raised into the
body.

The nearest bound signal wins, so a nested pool's runs each see their own,
and an interrupt never leaks into or out of a nested pool. Outside any run
nothing is bound: ``interrupted()`` is False and
``until_interrupted()`` never returns, so a body behaves the same run bare
or dispatched.

Setting is safe from any thread. A waiter on a loop is woken through that
loop's ``call_soon_threadsafe``; a waiter on a thread through a
``threading.Event``. Both come from ``Flag``, which a run's record also
waits on for its end.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from nu.lang.runtime import Context


__all__ = ["Flag", "RunSignal", "bind_signal", "signal_of"]


class Flag:
    """A one-way flag set from any thread, waited on by a thread or on any loop.

    A thread blocks on a ``threading.Event``; a waiter on a loop awaits a
    future that ``set`` resolves through that loop's ``call_soon_threadsafe``.
    The base of ``RunSignal``, and what a run's record waits on for its end.
    """

    __slots__ = ("_event", "_lock", "_waiters")

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        # Futures on some loop, each resolved through that loop when set.
        self._waiters: list[tuple[asyncio.AbstractEventLoop, asyncio.Future]] = []

    def set(self) -> bool:
        """Raise the flag. Safe from any thread; True the first time, False after."""
        with self._lock:
            if self._event.is_set():
                return False
            self._raised()
            self._event.set()
            waiters, self._waiters = self._waiters, []
        for loop, fut in waiters:
            with contextlib.suppress(RuntimeError):  # that loop is closed already
                loop.call_soon_threadsafe(_resolve, fut)
        return True

    def _raised(self) -> None:
        """What a subclass notes the moment the flag goes up, under the lock."""

    def is_set(self) -> bool:
        """Whether it was set."""
        return self._event.is_set()

    def wait(self, timeout: float | None = None) -> bool:
        """Block the calling thread until set, at most ``timeout``; whether it is set."""
        return self._event.wait(timeout)

    async def await_(self, timeout: float | None = None) -> bool:
        """Wait on the running loop until set, at most ``timeout``; whether it is set.

        Cancelling the await just drops the waiter.
        """
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        with self._lock:
            if self._event.is_set():
                return True
            self._waiters.append((loop, fut))
        try:
            await asyncio.wait({fut}, timeout=timeout)
        finally:
            with self._lock:
                self._waiters = [w for w in self._waiters if w[1] is not fut]
        return self._event.is_set()


class RunSignal(Flag):
    """One run's interrupt flag.

    Attributes:
        asked_at: wall clock time of the first interrupt, None until then.
    """

    __slots__ = ("asked_at",)

    def __init__(self) -> None:
        super().__init__()
        self.asked_at: float | None = None

    def _raised(self) -> None:
        self.asked_at = time.time()


def _resolve(fut: asyncio.Future) -> None:
    if not fut.done():
        fut.set_result(None)


def bind_signal(ctx: Context, sig: RunSignal) -> Context:
    """``ctx`` with ``sig`` bound as the nearest run signal."""
    return ctx.bind(RunSignal, sig)


def signal_of(ctx: Context) -> RunSignal | None:
    """The nearest run signal bound on ``ctx``, None outside any run."""
    if ctx is None or not ctx.has(RunSignal):
        return None
    return ctx.get(RunSignal)
