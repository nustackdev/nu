"""``ThreadPool``: the thread executor's fabric (kind ``"threads"``).

A pool of daemon threads in this process, fed from one FIFO queue.
``dispatch`` compiles the body, queues it and hands back a task handle at
once; a free thread takes it, binds the task's own ``TaskSignal`` on the
pool's base Context, and runs it with the sync runner inside a copy of the
dispatcher's Python contextvars.

Verbs: ``revoke`` (a task still in the queue never starts) and a
cooperative ``interrupt`` (the body polls ``interrupted()`` or blocks in
``until_interrupted()``). No ``cancel``, ``stop`` or ``kill``: Python cannot
safely raise into another thread (an async exception lands at an arbitrary
bytecode and skips the ``finally`` of C code), and a thread cannot be
killed.

Why not ``concurrent.futures.ThreadPoolExecutor``: its threads are joined at
interpreter exit, so one stuck body would hang the host's exit, and a
queued item cannot be taken back.
"""

from __future__ import annotations

import collections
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
from nustd.executor import ExecutorClosed, ExecutorFabric, UnknownHandle, Unsupported
from nustd.executor._book import TaskBook
from nustd.executor.handle import is_handle, new_ids
from nustd.executor.signal import bind_signal
from nustd.executor.status import Status


if TYPE_CHECKING:
    from collections.abc import Mapping

    from nu.engine import Program
    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.executor.handle import Handle


__all__ = ["ThreadPool"]


log = logging.getLogger("nustd.threads")


class _Item:
    """One queued task: its handle, its compiled body, and the dispatcher's contextvars."""

    __slots__ = ("handle", "program", "vars")

    def __init__(
        self, handle: dict[str, object], program: Program, cvars: contextvars.Context
    ) -> None:
        self.handle = handle
        self.program = program
        self.vars = cvars


class ThreadPool(ExecutorFabric):
    """Runs dispatched bodies on daemon threads of this process.

    Args:
        name: the pool's name; threads are named ``nu:{name}-t{n}``.
        max_workers: the most threads running bodies at once. Tasks past it
            wait in the queue, ``pending`` and revocable.
        grace: how long the close waits for running tasks after it
            interrupts them; what is left is abandoned and recorded ``lost``.
        init: a bracket entered once when the pool opens, on the Context
            where the pool is provided; every body sees what it binds. Torn
            down at close.
        strict: round-trip every body through ``nu.lang.wire`` at dispatch,
            so a body that could not cross to a process fails here too.

    Notes:
        - The base Context of every body is the one the pool was provided
          in, plus ``init``, plus the shipped args, plus the task's own
          ``TaskSignal``. The dispatcher's Nu Context never crosses; its
          Python contextvars do (a copy per task, as ``asyncio.to_thread``).
        - Async-only bodies (a ``Race``, ``Watch``) are refused at dispatch
          with ``Unsupported``: a thread runs the sync runner.
        - No isolation: a crash or OOM takes the host. Fabrics in the base
          Context are used from several threads at once; thread safety is
          the body's business.
        - Every verb is non-blocking (a queue put, an event set), so the
          async twins never block the loop.
        - A body's error never raises at the dispatcher: it is kept on the
          task's Status (exit ``failed``) and logged at ``nustd.threads``.
    """

    kind: ClassVar[str] = "threads"
    capabilities: ClassVar[frozenset[str]] = frozenset({"revoke", "interrupt", "sync"})

    def __init__(
        self,
        name: str = "nu",
        max_workers: int = 4,
        grace: float = 5.0,
        init: Bracket | None = None,
        strict: bool = False,
    ) -> None:
        if max_workers < 1:
            msg = f"max_workers must be at least 1, got {max_workers}"
            raise ValueError(msg)
        self.name = name
        self.max_workers = max_workers
        self.grace = grace
        self.init = init
        self.strict = strict
        self.ids = new_ids()
        self._book = TaskBook()
        self._cond = threading.Condition()
        self._queue: collections.deque[_Item] = collections.deque()
        self._threads: set[threading.Thread] = set()
        self._idle = 0  # threads not running a body (waiting, or just started)
        self._closed = False
        self._base: Context | None = None
        self._stack: contextlib.ExitStack | contextlib.AsyncExitStack | None = None

    def __repr__(self) -> str:
        return f"ThreadPool(name={self.name!r}, max_workers={self.max_workers})"

    # --- lifecycle -------------------------------------------------------

    def setup(self, ctx: Context) -> None:
        """Take the provide-site Context as the base and enter ``init`` on it."""
        if self.init is None:
            self._base = ctx
            return
        stack = contextlib.ExitStack()
        self._base = stack.enter_context(self.init._enter(ctx))
        self._stack = stack

    async def asetup(self, ctx: Context) -> None:
        """Async ``setup``: ``init`` entered on the loop."""
        if self.init is None:
            self._base = ctx
            return
        stack = contextlib.AsyncExitStack()
        self._base = await stack.enter_async_context(self.init._aenter(ctx))
        self._stack = stack

    def cleanup(self) -> None:
        """Close: revoke queued, interrupt running, wait ``grace``, abandon the rest, exit ``init``."""
        deadline = self._close()
        for record in self._book.live():
            record.done.wait(max(deadline - time.monotonic(), 0.0))
        self._abandon()
        stack, self._stack = self._stack, None
        if isinstance(stack, contextlib.ExitStack):
            stack.close()

    async def acleanup(self) -> None:
        """Async ``cleanup``: the waits are awaits on the loop, no thread held."""
        deadline = self._close()
        for record in self._book.live():
            await self._book.await_(record.handle, max(deadline - time.monotonic(), 0.0))
        self._abandon()
        stack, self._stack = self._stack, None
        if isinstance(stack, contextlib.AsyncExitStack):
            await stack.aclose()
        elif isinstance(stack, contextlib.ExitStack):
            stack.close()

    def _close(self) -> float:
        """Refuse new work, revoke the queue, interrupt what runs; the deadline for the wait."""
        deadline = time.monotonic() + self.grace
        with self._cond:
            self._closed = True
            queued = list(self._queue)
            self._queue.clear()
            self._cond.notify_all()
        for item in queued:
            self._book.end(item.handle, exit="revoked")
        for record in self._book.live():
            self._book.ask(record.handle, "interrupted")
        return deadline

    def _abandon(self) -> None:
        """Record every task still running past ``grace`` as ``lost``; its daemon thread is left."""
        for record in self._book.live():
            log.warning(
                "%s: task %s still running %.1fs after its interrupt; abandoned on its daemon thread",
                self.name,
                record.handle["id"],
                self.grace,
            )
            self._book.end(record.handle, exit="lost")

    # --- dispatch -----------------------------------------------------------

    def dispatch(self, term: object, worker: object = None) -> Handle:
        """Queue ``term`` as a task; its handle at once (the task may still be pending).

        Raises:
            Unsupported: ``worker`` given (no cap ``workers``), or ``term``
                is async-only.
            ExecutorClosed: the pool is closed or closing.
        """
        if worker is not None:
            raise Unsupported(self.kind, "dispatch", "worker= needs cap 'workers'")
        if self.strict:
            term = wire.loads(wire.dumps(term))
        program = self._compile(term)
        number = self.ids.next()
        handle: dict[str, object] = {
            **self.ids.base(self.kind, "task"),
            "id": f"{self.kind}:{self.ids.owner}:t{number}",
            "pool": self.name,
            "task": number,
        }
        item = _Item(handle, program, contextvars.copy_context())
        with self._cond:
            if self._closed:
                msg = f"the thread pool {self.name!r} is closed"
                raise ExecutorClosed(msg, cause="stopped")
            self._book.add(handle, state="pending")
            self._queue.append(item)
            if self._idle < len(self._queue) and len(self._threads) < self.max_workers:
                self._spawn()
            self._cond.notify()
        return handle  # type: ignore[return-value]

    async def adispatch(self, term: object, worker: object = None) -> Handle:
        """Async ``dispatch``. Never blocks the loop: a queue put."""
        return self.dispatch(term, worker)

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
        """Start one more serving thread. Called under ``_cond``."""
        thread = threading.Thread(
            target=self._serve, name=f"nu:{self.name}-t{len(self._threads)}", daemon=True
        )
        self._threads.add(thread)
        self._idle += 1
        thread.start()

    def _serve(self) -> None:
        """A serving thread: take tasks in order until the pool closes."""
        me = threading.current_thread()
        while True:
            with self._cond:
                while not self._queue and not self._closed:
                    self._cond.wait()
                if not self._queue:
                    self._idle -= 1
                    self._threads.discard(me)
                    return
                item = self._queue.popleft()
                self._idle -= 1
                # Under the same lock as revoke, so a task is either revoked or started.
                started = self._book.start(item.handle)
            if started:
                self._run(item)
            with self._cond:
                self._idle += 1

    def _run(self, item: _Item) -> None:
        from nu.lang.helpers.evaluation import eval as eval_program

        record = self._book.find(item.handle)
        if record is None:  # ended meanwhile (close abandoned it)
            return
        ctx = bind_signal(self._base, record.signal)  # type: ignore[arg-type]
        error: BaseException | None = None
        try:
            item.vars.run(eval_program, item.program, ctx)
        except BaseException as exc:
            error = exc
            log.warning("%s: task %s failed: %r", self.name, item.handle["id"], exc)
        self._book.end(item.handle, error=error)

    # --- verbs ----------------------------------------------------------------

    def revoke(self, task: object) -> bool:
        """Take a queued task back so it never starts (exit ``revoked``). False once started or ended."""
        tid = self._own(task, "revoke")
        with self._cond:
            for item in self._queue:
                if item.handle["id"] == tid:
                    self._queue.remove(item)
                    break
            else:
                return False
            self._book.end(item.handle, exit="revoked")
        return True

    async def arevoke(self, task: object) -> bool:
        """Async ``revoke``."""
        return self.revoke(task)

    def interrupt(self, target: object) -> None:
        """Set the task's interrupt flag; the body decides. No effect once ended."""
        self._own(target, "interrupt")
        self._book.ask(target, "interrupted")  # type: ignore[arg-type]

    async def ainterrupt(self, target: object) -> None:
        """Async ``interrupt``."""
        self.interrupt(target)

    def status(self, target: object) -> Status:
        """The task's record, alive or ended. A handle another pool issued is answered by ``probe``."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return self.probe(target)  # type: ignore[arg-type]
        return self._book.status(self._own(target, "status"))

    def wait(self, target: object, timeout: float | None = None) -> Status:
        """Block until the task ends, at most ``timeout``; its status then. A foreign handle reads ``probe``."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return self.probe(target)  # type: ignore[arg-type]
        return self._book.wait(self._own(target, "wait"), timeout)

    async def await_exit(self, target: object, timeout: float | None = None) -> Status:
        """Wait on the loop until the task ends, at most ``timeout``; its status then. A foreign handle reads ``probe``."""
        if is_handle(target) and not self.owns(target):  # type: ignore[arg-type]
            return self.probe(target)  # type: ignore[arg-type]
        return await self._book.await_(self._own(target, "wait"), timeout)

    def _own(self, target: object, verb: str) -> str:
        """The id of a task handle this pool issued.

        Raises:
            Unsupported: a worker handle (a thread pool has no workers).
            UnknownHandle: not a task handle this pool issued.
        """
        if is_handle(target) and target.get("level") != "task":  # type: ignore[union-attr]
            raise Unsupported(self.kind, verb, "a thread pool has no workers, only task handles")
        if not is_handle(target):
            raise UnknownHandle(f"not a threads task handle: {target!r}")
        if not self.owns(target):  # type: ignore[arg-type]
            raise UnknownHandle(f"{target['id']} was issued by another thread pool")  # type: ignore[index]
        return str(target["id"])  # type: ignore[index]

    # --- by handle, no instance -----------------------------------------------

    @classmethod
    def probe(cls, handle: Mapping[str, object]) -> Status:
        """What can be said about a threads task from outside its pool.

        Only that it is ``ended`` with exit ``lost``, cause ``crashed``, when its owner process
        on this host is gone. While the owner lives (or on another host) its
        state is only in that pool's books.

        Raises:
            UnknownHandle: the owner may still be alive; ask its pool.
        """
        if not is_handle(handle):
            raise UnknownHandle(f"not a handle: {handle!r}")
        if handle.get("host") == _hostname() and not _pid_alive(handle.get("owner_pid")):
            return Status(
                handle=dict(handle),  # type: ignore[arg-type]
                level=str(handle.get("level", "task")),
                state="ended",
                exit="lost",
                cause="crashed",
            )
        msg = f"{handle.get('id')} is owned by another live thread pool; only it knows the state"
        raise UnknownHandle(msg)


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
