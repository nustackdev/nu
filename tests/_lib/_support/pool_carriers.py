"""Helpers for the mp pool tests that have to survive a ``spawn``.

Under the default ``spawn`` start method a carrier's ``ctx`` bracket is pickled
into the child, and a class is pickled *by reference*. Anything a test wants a
carrier to come up holding therefore has to live in an importable module, not in
the test file (which pytest imports by path under ``--import-mode=importlib``).

Nu terms are different: they pickle by value, so a resident body or a teleported
tree can be built inline in a test. The trees here are shared only because more
than one test wants them.
"""

from __future__ import annotations

import asyncio
import gc
import multiprocessing
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from multiprocessing.connection import Connection
from pathlib import Path
from typing import TYPE_CHECKING

import nu
from nu.lang import ScalarQuery


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime
    from nustd.pool import CarrierHandle


__all__ = [
    "RESIDENT",
    "AGuarded",
    "ASlowTouch",
    "Block",
    "CrashInInit",
    "Deaf",
    "DeafSlowTouch",
    "Die",
    "Exits",
    "ForkSleeper",
    "Guarded",
    "HoldAfterHangup",
    "IgnoreTerm",
    "Interrupts",
    "LeftThread",
    "LeftWork",
    "LingerAfterSend",
    "LoseParentAtLookup",
    "Marker",
    "MarkerSeen",
    "NestedSpawn",
    "Shell",
    "Sleeper",
    "SlowInit",
    "SlowTouch",
    "Spin",
    "Stubborn",
    "TermAtHangup",
    "Touch",
    "carrier_handle",
    "runs_on",
]


class Marker(nu.Fabric):
    """A trivial fabric a carrier can be brought up holding, to prove ``ctx`` was entered.

    Bound on the child's Context by a ``ctx`` bracket; a teleported
    ``FabricRef(Marker)`` read then sees it.
    """

    def __init__(self, label: str = "unset") -> None:
        self.label = label

    def setup(self, ctx: object) -> None:
        """Nothing to build; the instance is the whole fabric."""


class MarkerSeen(ScalarQuery):
    """The label of the ``Marker`` a lookup at ``tags`` resolves to, or None when none does.

    Reads through the Context's own fallback, so it shows which binding a
    tagged lookup lands on, in a parent or a carrier alike.
    """

    def __init__(self, *tags: object) -> None:
        super().__init__()
        self._tags = tags

    def _seen(self, rt: Runtime) -> object:
        ctx = rt.ctx
        return ctx.get(Marker, *self._tags).label if ctx.has(Marker, *self._tags) else None

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        return self._seen

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return self._seen(rt)

        return athunk


class IgnoreTerm(nu.Fabric):
    """A fabric whose setup makes the carrier ignore SIGTERM, so a kill has to escalate.

    Brought up through ``ctx``: the carrier's main thread runs the bracket,
    which is where a signal disposition can be set. A kill then spends its
    full grace in the SIGTERM wait before SIGKILL ends it.
    """

    def setup(self, ctx: object) -> None:
        """Install SIG_IGN for SIGTERM in the carrier."""
        signal.signal(signal.SIGTERM, signal.SIG_IGN)


class Block(ScalarQuery):
    """Holds the loop it runs on for ``seconds``, so nothing else on it runs meanwhile.

    Dispatched to a carrier, it keeps the carrier from reading its pipe, so
    the ack for whatever is sent next is delayed by that long.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            time.sleep(self._seconds)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            time.sleep(self._seconds)  # blocking is the point

        return athunk


class Spin(ScalarQuery):
    """A sync busy loop for ``seconds``: never yields, never sleeps, holds the carrier's loop.

    The shape a cooperative cancel cannot reach; only a signal into the
    body ends it early. Yields how long it actually spun.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _spin(self) -> float:
        start = time.monotonic()
        deadline = start + self._seconds
        while time.monotonic() < deadline:
            pass
        return time.monotonic() - start

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return self._spin()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return self._spin()

        return athunk


class Touch(nu.Fabric):
    """A fabric whose teardown writes ``path``: proof that ctx teardown ran in a carrier."""

    def __init__(self, path: str) -> None:
        self.path = path

    def setup(self, ctx: object) -> None:
        """Nothing to build."""

    def cleanup(self) -> None:
        """Leave the mark."""
        Path(self.path).write_text("torn down")


class SlowTouch(Touch):
    """``Touch`` whose teardown takes ``seconds`` first: one a second SIGTERM could cut short."""

    def __init__(self, path: str, seconds: float) -> None:
        super().__init__(path)
        self.seconds = seconds

    def cleanup(self) -> None:
        """Take a while, then leave the mark."""
        time.sleep(self.seconds)
        super().cleanup()


class ASlowTouch(Touch):
    """``Touch`` whose teardown awaits ``seconds`` first: a slow teardown that leaves the loop free."""

    def __init__(self, path: str, seconds: float) -> None:
        super().__init__(path)
        self.seconds = seconds

    async def acleanup(self) -> None:
        """Wait a while, then leave the mark."""
        await asyncio.sleep(self.seconds)
        super().cleanup()


class DeafSlowTouch(SlowTouch):
    """``SlowTouch`` in a carrier that ignores SIGTERM: a teardown the SIGTERM rung cannot hurry."""

    def setup(self, ctx: object) -> None:
        """Install SIG_IGN for SIGTERM in the carrier."""
        signal.signal(signal.SIGTERM, signal.SIG_IGN)


class CrashInInit(nu.Fabric):
    """A fabric whose setup starts ``sleep`` in the carrier's group, notes its pid, then exits hard.

    The carrier dies before ``ready``: what the parent can still sweep then
    is the question.
    """

    def __init__(self, path: str, code: int) -> None:
        self.path = path
        self.code = code

    def setup(self, ctx: object) -> None:
        """Start the sleeper, write its pid to ``path``, ``os._exit``."""
        proc = subprocess.Popen(["/bin/sleep", "600"])
        Path(self.path).write_text(str(proc.pid))
        os._exit(self.code)


class Shell(ScalarQuery):
    """Runs ``cmd`` through ``os.system``: a shell child that inherits whatever is inheritable."""

    def __init__(self, cmd: str) -> None:
        super().__init__()
        self._cmd = cmd

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return os.system(self._cmd)  # noqa: S605

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return os.system(self._cmd)  # noqa: S605

        return athunk


class Die(ScalarQuery):
    """``os._exit(code)`` from inside a body: the carrier crashes, no teardown, no reply."""

    def __init__(self, code: int) -> None:
        super().__init__()
        self._code = code

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            os._exit(self._code)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            os._exit(self._code)

        return athunk


class Guarded(ScalarQuery):
    """Sleeps ``seconds`` inside a ``try``/``finally`` that writes ``path`` on the way out.

    How a body's own ``finally`` is observed from outside the carrier,
    whatever ended the body: a cancel, an interrupt or a SIGTERM.
    """

    def __init__(self, path: str, seconds: float) -> None:
        super().__init__()
        self._path = path
        self._seconds = seconds

    def _run(self) -> None:
        try:
            time.sleep(self._seconds)
        finally:
            Path(self._path).write_text("finally ran")

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            self._run()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            self._run()

        return athunk


class Sleeper(ScalarQuery):
    """Starts ``sleep seconds`` as a subprocess of the carrier and yields its pid.

    The subprocess is left running, in the carrier's process group, which is
    what the pool's ``killpg`` and the carrier's parent watch are for.
    """

    def __init__(self, seconds: float, *, deaf: bool = False) -> None:
        super().__init__()
        self._seconds = seconds
        self._deaf = deaf

    def _start(self) -> int:
        if self._deaf:  # ignores SIGTERM: only a SIGKILL ends it
            line = f"trap '' TERM; exec /bin/sleep {self._seconds}"
            return subprocess.Popen(["/bin/sh", "-c", line]).pid  # noqa: S603
        proc = subprocess.Popen(["/bin/sleep", str(self._seconds)])  # noqa: S603
        return proc.pid

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return self._start()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return self._start()

        return athunk


def _grandchild(queue: object) -> None:
    """What ``NestedSpawn`` runs in the carrier's own child: report pid and pgid."""
    queue.put((os.getpid(), os.getpgrp()))  # type: ignore[attr-defined]


class NestedSpawn(ScalarQuery):
    """A body that uses ``multiprocessing`` itself: spawn one child, yield its (pid, pgid).

    Only possible because carriers are not daemon processes.
    """

    def _nest(self) -> tuple[int, int]:
        ctx = multiprocessing.get_context("spawn")
        queue = ctx.SimpleQueue()
        proc = ctx.Process(target=_grandchild, args=(queue,))
        proc.start()
        try:
            return queue.get()
        finally:
            proc.join(timeout=10)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return self._nest()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return self._nest()

        return athunk


class SlowInit(nu.Fabric):
    """A fabric whose setup takes ``seconds``: a carrier that stays ``starting`` that long."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds

    def setup(self, ctx: object) -> None:
        """Take a while."""
        time.sleep(self.seconds)


class Stubborn(ScalarQuery):
    """A sync busy loop that swallows ``KeyboardInterrupt`` and keeps going, for ``seconds``.

    The body the SIGINT rung cannot end: only SIGTERM (``SystemExit``) or
    SIGKILL do. Holds the carrier's loop the whole time.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _spin(self) -> None:
        deadline = time.monotonic() + self._seconds
        while time.monotonic() < deadline:
            try:
                while time.monotonic() < deadline:
                    pass
            except KeyboardInterrupt:
                continue

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            self._spin()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            self._spin()

        return athunk


class AGuarded(ScalarQuery):
    """An async sleep of ``seconds`` in a ``try``/``finally`` that writes ``path``.

    The cooperative twin of ``Guarded``: it yields to the loop, so a cancel
    reaches it and its ``finally`` runs.
    """

    def __init__(self, path: str, seconds: float) -> None:
        super().__init__()
        self._path = path
        self._seconds = seconds

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            msg = "AGuarded is async only; pool carriers run bodies async"
            raise NotImplementedError(msg)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            try:
                await asyncio.sleep(self._seconds)
            finally:
                Path(self._path).write_text("finally ran")

        return athunk


class Deaf(ScalarQuery):
    """An async sleep of ``seconds`` that swallows every cancel: deaf to cancel, yet it yields.

    It leaves the loop free, so a carrier's own calls (``shutdown``) run
    beside it; only an end of its carrier ends it early.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            msg = "Deaf is async only; pool carriers run bodies async"
            raise NotImplementedError(msg)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            deadline = time.monotonic() + self._seconds
            while time.monotonic() < deadline:
                try:
                    await asyncio.sleep(0.01)
                except asyncio.CancelledError:
                    continue

        return athunk


class Exits(ScalarQuery):
    """Calls ``sys.exit(code)``: a body that asks its process to exit."""

    def __init__(self, code: int) -> None:
        super().__init__()
        self._code = code

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            sys.exit(self._code)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            sys.exit(self._code)

        return athunk


class OwnCancel(ScalarQuery):
    """Raises ``CancelledError`` nobody asked for, as awaiting a cancelled future does."""

    def __init__(self) -> None:
        super().__init__()

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            raise asyncio.CancelledError

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            raise asyncio.CancelledError

        return athunk


class Interrupts(ScalarQuery):
    """Raises ``KeyboardInterrupt``: a body that ends as a Ctrl+C would end it."""

    def __init__(self) -> None:
        super().__init__()

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            raise KeyboardInterrupt

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            raise KeyboardInterrupt

        return athunk


class ForkSleeper(ScalarQuery):
    """A plain ``os.fork`` child that sleeps ``seconds``; yields its pid.

    Unlike an exec'd child it keeps every descriptor the carrier has,
    inheritable or not: the carrier's pipe and its exit sentinel stay open
    for as long as it lives, so only a watch on the carrier's pid sees the
    carrier go.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _fork(self) -> int:
        pid = os.fork()
        if pid == 0:
            time.sleep(self._seconds)
            os._exit(0)
        return pid

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return self._fork()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return self._fork()

        return athunk


class HoldAfterHangup(ScalarQuery):
    """Hangs up the carrier's pipe to the parent, then holds the loop for ``seconds``.

    The shape "the pipe closed but the process lingers": the parent reads EOF
    while the carrier is still very much there.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _run(self) -> None:
        for obj in gc.get_objects():
            if isinstance(obj, Connection) and not obj.closed:
                with socket.socket(fileno=os.dup(obj.fileno())) as sock:
                    sock.shutdown(socket.SHUT_RDWR)
        time.sleep(self._seconds)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            self._run()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            self._run()

        return athunk


class _Patch(ScalarQuery):
    """A body that rigs the carrier it runs in, once, through ``_rig``."""

    def __init__(self) -> None:
        super().__init__()

    def _rig(self) -> None:
        raise NotImplementedError

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            self._rig()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            self._rig()

        return athunk


class LeftThread(_Patch):
    """Leaves a non-daemon thread sleeping ``seconds``: the interpreter's exit waits on it.

    A carrier that ended its loop and swept its group is then still there,
    held up in the interpreter's shutdown, until the thread ends or a
    SIGKILL does.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _rig(self) -> None:
        threading.Thread(target=time.sleep, args=(self._seconds,), daemon=False).start()


def _write_later(path: str, seconds: float) -> None:
    time.sleep(seconds)
    Path(path).write_text("finished")


class LeftWork(_Patch):
    """Leaves work in the carrier's group that writes ``path`` after ``seconds``: the exit waits on it.

    ``via="process"``: a non-daemon ``multiprocessing`` child, which the
    interpreter's exit joins. ``via="thread"``: a non-daemon thread waiting
    on a shell subprocess, which the exit joins the same way.
    """

    def __init__(self, path: str, seconds: float, *, via: str) -> None:
        super().__init__()
        self._path = path
        self._seconds = seconds
        self._via = via

    def _rig(self) -> None:
        if self._via == "process":
            ctx = multiprocessing.get_context("fork")
            ctx.Process(target=_write_later, args=(self._path, self._seconds), daemon=False).start()
            return
        line = f"sleep {self._seconds}; echo finished > '{self._path}'"
        threading.Thread(
            target=subprocess.run, args=(["/bin/sh", "-c", line],), daemon=False
        ).start()


class LingerAfterSend(_Patch):
    """Makes every frame the carrier sends take ``seconds`` more, after it is written.

    A sender thread descheduled right after its write: the parent has the
    frame and acts on it while the carrier still holds its send lock.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _rig(self) -> None:
        send, seconds = Connection.send_bytes, self._seconds

        def linger(conn: Connection, *args: object, **kwargs: object) -> None:
            send(conn, *args, **kwargs)  # type: ignore[arg-type]
            time.sleep(seconds)

        Connection.send_bytes = linger  # type: ignore[method-assign]


class TermAtHangup(_Patch):
    """Makes the carrier SIGTERM itself as it closes its pipe on the way out.

    A stop signal landing while the carrier is already leaving: the
    parent's SIGTERM rung, or the parent watch firing, a moment too late.
    """

    def _rig(self) -> None:
        close = Connection.close

        def hangup(conn: Connection) -> None:
            Connection.close = close  # type: ignore[method-assign]
            os.kill(os.getpid(), signal.SIGTERM)
            close(conn)

        Connection.close = hangup  # type: ignore[method-assign]


class LoseParentAtLookup(_Patch):
    """Makes the carrier's next ``os.getppid`` SIGKILL the parent first, and answer once it is gone.

    The parent dying exactly as the carrier, on its way out, looks it up.
    """

    def _rig(self) -> None:
        getppid = os.getppid

        def lookup() -> int:
            os.getppid = getppid
            parent = getppid()
            os.kill(parent, signal.SIGKILL)
            while getppid() == parent:
                time.sleep(0.001)
            return getppid()

        os.getppid = lookup


# A body that never terminates: the thing Dispatch exists for. It holds no
# state across calls, so a test watches it through the pool (running, cancel,
# kill), never by reading back what it wrote.
RESIDENT = nu.ForeverDo(nu.Delay(0.005))


def runs_on(pool: object, target: object) -> tuple[str, ...]:
    """The runs (dispatched or teleported) on an mp carrier now, current then queued, by id."""
    handle, _ = pool._find(pool._num_of(target))  # type: ignore[attr-defined]
    if handle is None:
        return ()
    with handle._state:
        runs = ([handle.current] if handle.current is not None else []) + list(handle.queue)
    return tuple(str(ticket.run["run"]) for ticket in runs)


def carrier_handle(pool: object, num: int) -> CarrierHandle:
    """The carrier handle ``pool`` issues for carrier ``num``, whether it ever launched one or not.

    For tests that reach a carrier by its id (one that failed before its
    handle came back) or need a handle the pool never issued.
    """
    ids = pool.ids  # type: ignore[attr-defined]
    return ids.carrier("mp", num, num=num)


class Lingering(ScalarQuery):
    """Starts a non-daemon thread that sleeps ``seconds``: the carrier's exit waits for it to be joined."""

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _start(self) -> None:
        import threading

        threading.Thread(target=time.sleep, args=(self._seconds,), daemon=False).start()

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            self._start()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            self._start()

        return athunk
