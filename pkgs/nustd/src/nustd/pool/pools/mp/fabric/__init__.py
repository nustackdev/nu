"""``ProcessPool``: the fabric that owns N carrier processes.

``ProcessPool`` is the fabric of the *fleet*. One
``Provide`` at the top of a tree owns ``{id -> process}`` and answers the
pool's verbs over them: launch one, run a tree on one, interrupt, stop or kill one, read its status.

A carrier runs one run at a time. The pool keeps two queues, both in this
process: each held carrier's own (runs sent to it while it is busy), and the
pool queue (runs the pool places itself while ``limit`` carriers of its own
are up). Scheduling beyond that is the caller's. The one convenience the pool
does keep is warmth: with ``spares=N`` it holds N idle carriers ready, and a
launch or a placed run takes one of those before it spawns.

Parent-side shape, per carrier:

- a ``Process`` and its half of a duplex ``Pipe``
- its identity: pid from the spawn, pgid and start time from the ``ready``
  frame, the title it runs under
- an exit watch (``_exits.ExitWatch``): a pidfd on Linux, a kqueue on mac,
  the spawn sentinel elsewhere. Readable once the process has exited, whoever
  else still holds its pipe.
- a daemon sender thread: every frame to the child goes out through it, in
  order, so no caller blocks on the pipe and a cancel never overtakes its run
- a daemon reader thread waiting on the pipe and the exit watch together. It
  resolves waiters by token, sends the next queued run when the current one
  ends, and it is the one reaper: when the process is gone it reaps it,
  records the exit code and the cause, ends its runs (the current one by the
  cause, the queued ones ``revoked``), fails every caller still waiting with
  ``CarrierGone``, sweeps the process group and wakes whoever waits on the
  exit, sync or async.
- its current run, its queue, and the last errors its dispatched bodies raised

Ending a carrier is a ladder under one budget, ``grace``: a ``stop`` frame
first (polite, up to 60%), then SIGINT to its group (60%), SIGTERM (80%),
SIGKILL (95%), and the ladder returns by ``grace`` whatever happened. The
ratios are fixed. ``Stop`` runs it for one carrier, the pool's close runs it
for every carrier at once. Nothing on that path joins or blocks: the sync
form waits on events, the async form awaits futures the reader thread
resolves through the loop, and both give up at the deadline.

Containment is the carrier's own doing (see ``_carrier``): it leads its own
process group, so signals from here go to the group, the carrier and every
subprocess its bodies started, in one ``killpg``. Only once the child has told
us the group though, and never a group that is our own: before that the pid
alone is signalled. Spawned with SIGINT and SIGTERM masked, so the window
between the spawn and the child's own handlers is closed. Not daemon
processes, so bodies can use ``multiprocessing``; an ``atexit`` hook SIGKILLs
whatever is still up at interpreter exit, so that exit never joins a carrier.

And for the pool itself, books that close cannot miss: a closed flag no
launch gets past, a count of launches between spawn and registration, and
the carriers being ended on other threads. Close waits on both, within the
same budget, so a thread a cancelled await left behind never owns a process
the pool has forgotten.

Carrier ids are monotonic ints and are never reused, so a stale id is
detectably dead rather than silently a different carrier. What an exited
carrier left behind (its ``CarrierStatus``) stays readable, for the last
``_KEPT_EXITED`` exits.
"""

from __future__ import annotations

import asyncio
import atexit
import collections
import contextlib
import functools
import itertools
import logging
import multiprocessing as _mp
import multiprocessing.util  # its atexit joins every child; ours must register after it
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from multiprocessing import resource_tracker as _tracker
from multiprocessing.connection import wait as _wait_fds
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from nu.lang import wire
from nustd.pool.fabric import (
    POLITE,
    Cancelled,
    CarrierGone,
    CarrierHandle,
    CarrierStatus,
    Ids,
    PoolClosed,
    PoolError,
    PoolFabric,
    RunBook,
    RunHandle,
    RunStatus,
    UnknownHandle,
    astop_run,
    carrier_of,
    stop_run,
)

from ._carrier import _GUARD, _pool_carrier_main
from ._exits import ExitWatch, cause_of


if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from multiprocessing.connection import Connection
    from multiprocessing.context import BaseContext, Process

    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.pool.fabric import Handle


__all__ = ["ProcessPool"]


log = logging.getLogger("nustd.pool.pools.mp")

# The ladder, as shares of ``grace``: polite until the first rung (``POLITE``,
# the share every pool's stop gives the polite part), then each signal at its
# mark. Fixed on purpose; only ``grace`` is a knob.
_RUNGS = ((POLITE, signal.SIGINT), (0.8, signal.SIGTERM), (0.95, signal.SIGKILL))
# The ladder's forced end, for a run's ``stop`` that spent its grace on the
# interrupt and the cancel: SIGTERM at once, SIGKILL at 80% of what is left.
_FORCED = ((0.0, signal.SIGTERM), (0.8, signal.SIGKILL))
# How many exited carriers' records the pool keeps for ``status`` and ``wait``.
_KEPT_EXITED = 1024
# How many dispatched-body errors each carrier's status keeps, newest last.
_KEPT_ERRORS = 16
# Who ended a carrier, strongest last: a later, stronger claim wins.
_HINT_RANK = {"stopped": 0, "killed": 1, "init_failed": 2, "parent_died": 3}
# Verbs that end a run that has not started yet, where it stands.
_ENDING = ("cancelled", "stopped", "killed")
# The shortest ladder a placed carrier gets after its run's stop used the budget.
_MIN_LADDER = 0.5

# --- process identity, for probe and reap -----------------------------------------


def _proc_start(pid: int) -> str | None:
    """The OS start time of process ``pid``, as a stable string; None when it is gone.

    Linux: field 22 of ``/proc/<pid>/stat`` (clock ticks since boot). mac and
    the BSDs: ``ps -o lstart=``. Guards against a reused pid: the same pid
    with another start time is another process.
    """
    stat = Path(f"/proc/{pid}/stat")
    if sys.platform.startswith("linux"):
        try:
            raw = stat.read_text()
        except OSError:
            return None
        # The command sits in parentheses and may hold spaces: split after it.
        fields = raw[raw.rindex(")") + 2 :].split()
        return fields[19]  # field 22 overall; fields here start at 3
    try:
        out = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ["ps", "-o", "lstart=", "-p", str(pid)],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = out.stdout.strip()
    return text or None


def _same_process(handle: CarrierHandle) -> bool:
    """Whether the process a carrier handle names is still that process, leading its group."""
    pid, pgid, start = handle.get("pid"), handle.get("pgid"), handle.get("proc_start")
    if not isinstance(pid, int) or not isinstance(pgid, int) or start is None:
        return False
    try:
        if os.getpgid(pid) != pgid:
            return False
    except OSError:
        return False
    return _proc_start(pid) == start


class _Reply:
    """A one-shot slot a reader thread fills and a caller waits on.

    A sync caller blocks on ``event``. An async caller hands its loop in and
    awaits ``future``, which ``set`` resolves through that loop, so no thread
    is held while it waits and cancelling the await is a plain cancellation.
    The first ``set`` wins; later ones are dropped.
    """

    __slots__ = ("event", "future", "kind", "loop", "value")

    def __init__(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        self.event = threading.Event()
        self.kind: str | None = None
        self.value: object = None
        self.loop = loop
        self.future: asyncio.Future | None = None if loop is None else loop.create_future()

    def set(self, kind: str, value: object) -> None:
        """Fill the slot and wake the waiter, once. Safe from any thread."""
        if self.event.is_set():
            return
        self.kind = kind
        self.value = value
        self.event.set()
        if self.future is not None:
            with contextlib.suppress(RuntimeError):  # that loop is closed already
                self.loop.call_soon_threadsafe(_resolve, self.future, None)  # type: ignore[union-attr]

    def result(self) -> object:
        """What came back: the value, or the error raised."""
        if self.kind in ("err", "gone"):
            raise self.value  # type: ignore[misc]
        return self.value

    def wait(self, timeout: float | None) -> object:
        """Block for the reply; raise what came back, or time out."""
        if not self.event.wait(timeout):
            raise TimeoutError("carrier did not reply in time")
        return self.result()

    async def await_(self, timeout: float | None = None) -> object:
        """Wait for the reply on the loop it was made for; raise what came back, or time out.

        The timeout is a plain ``asyncio.wait``, which leaves the future
        alone and raises a cancellation as a cancellation. ``wait_for`` on
        3.10 would hand the result back instead when the reply resolves in
        the same moment the caller is cancelled.
        """
        if timeout is None:
            await self.future  # type: ignore[misc]
        else:
            done, _ = await asyncio.wait({self.future}, timeout=timeout)  # type: ignore[type-var]
            if not done:
                raise TimeoutError("carrier did not reply in time")
        return self.result()


class _Ticket:
    """One run, parent side: what to send, where it is, and who waits on it.

    ``kind`` is the frame it goes out as: ``"exec"`` for a teleport (the
    reply is its value) or ``"dispatch"`` (the reply is the carrier's ack).
    ``payload`` is the body, already through ``wire.dumps`` in the caller's
    thread, so a body that does not ship fails there. ``num`` is the carrier
    it runs on, or will: a run in the pool queue has its carrier's id
    reserved before the carrier exists. ``owns`` marks a run the pool placed
    on a carrier of its own. ``token`` is its frame token once sent.

    The ticket stays on the run's record for as long as the book keeps it
    (the last ``_KEPT_EXITED`` ends), the body's bytes do not: ``take``
    hands them over once, as the run is sent or ends unsent.
    """

    __slots__ = ("kind", "num", "owns", "payload", "reply", "run", "token")

    def __init__(self, kind: str, payload: bytes, reply: _Reply) -> None:
        self.kind = kind
        self.payload = payload
        self.reply = reply
        self.run: RunHandle | None = None
        self.num: int | None = None
        self.owns = False
        self.token: int | None = None

    def take(self) -> bytes:
        """The body's bytes, handed over once: the ticket keeps none after."""
        payload, self.payload = self.payload, b""
        return payload


class _Carrier:
    """Parent-side handle on one carrier process: pipe, exit watch, reader and sender threads, its runs.

    A carrier runs one run at a time. ``current`` is the run sent to it and
    not finished; runs sent while it is busy wait in ``queue``, in order,
    and the reader thread sends the next one when the current one's last
    frame comes in. Every frame to the child goes through one sender thread,
    in order, so a cancel or an interrupt can never overtake the run it
    names and no caller ever blocks on the pipe.

    Its reader thread is the only thing that reaps the process. Everything
    else that ends a carrier (stop, the ladder's signals, kill) only signals
    and then waits for the exit record the reader fills in.
    """

    def __init__(
        self,
        num: int,
        proc: Process,
        conn: Connection,
        *,
        ids: Ids,
        handle_of: Callable[..., CarrierHandle],
        name: str = "nu",
        on_exit: Callable[[_Carrier], None] | None = None,
        book: RunBook | None = None,
        on_run_end: Callable[[_Carrier, _Ticket, RunStatus | None], None] | None = None,
        grace: float = 5.0,
    ) -> None:
        self.num = num
        self.proc = proc
        self.conn = conn
        self.name = name
        self._on_exit = on_exit
        self._ids = ids
        self._handle_of = handle_of
        self._book = book or RunBook()
        self._on_run_end = on_run_end
        self._grace = grace
        # Set by the pool when it placed this carrier for one run of its own.
        self.placed = False
        # Identity. The pid is known from the spawn; the group and the start
        # time arrive from the child. Until the group does, every signal goes
        # to the pid alone.
        self.pid: int = proc.pid  # type: ignore[assignment]
        self.pgid: int | None = None
        self.started_at: float | None = None
        self._tokens = itertools.count()
        self._state = threading.Lock()
        # The run on it now, the runs waiting on it, and the sent runs by
        # token (the current one, until its last frame).
        self.current: _Ticket | None = None
        self.queue: collections.deque[_Ticket] = collections.deque()
        self._tickets: dict[int, _Ticket] = {}
        self._pending: dict[int, _Reply] = {}
        self._errors: collections.deque[tuple[str, BaseException]] = collections.deque(
            maxlen=_KEPT_ERRORS
        )
        self._ready = threading.Event()
        self._ready_error: BaseException | None = None
        self._closed = False
        # Who started this carrier's end, for the cause. See ``mark``.
        self._hint: str | None = None
        self._stop_sent = False
        # SIGTERM goes out once. In the child it is one-shot too; a repeat
        # would cut the teardown the first one started.
        self._termed = False
        # Exit record, filled once on the reader thread. ``_recorded`` flips
        # first (code and cause are in), ``_exited`` last, once the pool's
        # books have the record too: whoever wakes on it finds them current.
        # ``_exit_waiters`` are futures on some loop, each woken through that
        # loop's ``call_soon_threadsafe``.
        self._recorded = False
        self._ended_at: float | None = None
        self._exited = threading.Event()
        self.exitcode: int | None = None
        self.cause: str | None = None
        self._exit_waiters: list[tuple[asyncio.AbstractEventLoop, asyncio.Future]] = []
        self.proc_start: str | None = None
        self.handle: CarrierHandle = self._make_handle()
        self._watch = ExitWatch(self.pid, proc.sentinel)
        self._outbox: queue.SimpleQueue[tuple | None] = queue.SimpleQueue()
        self._sender = threading.Thread(
            target=self._send_loop, name=f"nu-mp-pool-sender-{num}", daemon=True
        )
        self._reader = threading.Thread(
            target=self._read_loop,
            name=f"nu-mp-pool-reader-{num}",
            daemon=True,
        )
        _live_add(self)
        self._sender.start()
        self._reader.start()

    # --- sender thread -----------------------------------------------------

    def _send_loop(self) -> None:
        """Write every queued frame to the pipe, in order, until the carrier is gone.

        A frame that cannot be written means the child is going or gone; the
        reader sees that through the exit watch and answers everyone.
        """
        while True:
            frame = self._outbox.get()
            if frame is None:
                return
            try:
                wire.send(self.conn, frame)
            except (OSError, ValueError, EOFError):
                return
            except Exception:
                log.exception("carrier %s: a frame could not be sent", self.num)

    def _post(self, frame: tuple) -> None:
        """Queue a frame for the child. Never blocks."""
        self._outbox.put(frame)

    # --- reader thread ---------------------------------------------------

    def _read_loop(self) -> None:
        """Serve the pipe until the process is gone, then reap it and record the exit.

        The pipe and the exit watch are waited on together, so a carrier that
        is gone is seen as gone even when a grandchild still holds its pipe.
        A pipe that closes first (the carrier is on its way out) gets a short
        wait for the exit; past that, pending requests are failed without a
        code and the thread waits for the exit itself, however long it takes.
        """
        exited = False
        try:
            exited = self._serve_pipe()
        except Exception:
            log.exception("carrier %s: the reader failed", self.num)
        finally:
            # The pipe closed with the process still up: wait for its exit
            # (up to ``grace``) before failing anyone, so the error carries
            # a cause. Past that it is a carrier that went deaf: crashed.
            if not exited and not self._watch.wait(self._grace):
                self._abandon(
                    lambda: CarrierGone(
                        f"carrier {self.num} closed its pipe and did not exit",
                        handle=self.handle,
                        cause="crashed",
                    )
                )
                self._watch.wait(None)
            self._record(self._reap())

    def _serve_pipe(self) -> bool:
        """Frames until the pipe closes (False) or the process is gone (True)."""
        exit_fd = self._watch.fileno()
        while True:
            try:
                ready = _wait_fds([self.conn, exit_fd])
            except (OSError, ValueError):
                return False
            if exit_fd in ready:
                # Gone. Whatever it said on the way out is still in the pipe.
                self._drain()
                return True
            try:
                frame = wire.recv(self.conn)
            except (EOFError, OSError, ValueError):
                return False
            self._handle(frame)

    def _drain(self) -> None:
        """Read what is left in the pipe without blocking."""
        with contextlib.suppress(EOFError, OSError, ValueError):
            while self.conn.poll(0):
                self._handle(wire.recv(self.conn))

    def _reap(self) -> int | None:
        """The process is gone: reap it and read its code.

        The exit watch says the process has exited, so the ``waitpid`` behind
        ``join`` returns at once. Only this thread reaps. ``multiprocessing``
        itself polls its children now and then (``Process.start``,
        ``active_children``) and may get there first, which ``_code_of`` waits
        out. With only the sentinel to go by the process may still be on its
        way out, and the join waits for it.
        """
        try:
            self.proc.join()
            return _code_of(self.proc)
        except Exception:
            return None

    def _handle(self, frame: tuple) -> None:
        kind = frame[0]
        if kind == "group":
            # ('group', pgid): sent before the child's ctx is entered, so even
            # a crash in there leaves a group to sweep. Trusted only when the
            # child leads it (``_leads_group``).
            self.pgid = frame[1]
            return
        if kind == "ready":
            # ('ready', pid, pgid, started_at)
            _, _pid, self.pgid, self.started_at = frame
            self.proc_start = _proc_start(self.pid)
            self.handle = self._make_handle()
            self._ready.set()
            return
        if kind == "failed":
            self._ready_error = frame[1]
            self._ready.set()
            return
        token = frame[1]
        with self._state:
            ticket = self._tickets.get(token) if kind == "ack" else self._tickets.pop(token, None)
            reply = self._pending.pop(token, None)
        if ticket is None:
            return  # a frame for a run already answered for (its carrier is ending)
        if kind == "ack":
            self._book.start(ticket.run)
            if reply is not None:
                reply.set("ack", None)
            return
        status = self._end_ticket(ticket, kind, frame, reply)
        if self._on_run_end is not None:
            try:
                self._on_run_end(self, ticket, status)
            except Exception:
                log.exception(
                    "carrier %s: ending run %s failed",
                    self.num,
                    ticket.run.id if ticket.run else None,
                )
        self._next(ticket)

    def _end_ticket(
        self, ticket: _Ticket, kind: str, frame: tuple, reply: _Reply | None
    ) -> RunStatus | None:
        """A run's last frame: end its record, answer its caller."""
        run_id = ticket.run.id
        if kind in ("ok", "done"):
            status = self._book.end(ticket.run)
            if reply is not None:
                reply.set("ok", frame[2] if kind == "ok" else None)
            return status
        if kind == "err":
            status = self._book.end(ticket.run, error=frame[2])
            if reply is not None:
                reply.set("err", frame[2])
            if ticket.kind == "dispatch":
                self._dispatch_failed(run_id, frame[2])
            return status
        # cancelled in the child, or ended by SIGINT: a cancel if one was asked
        record = self._book.find(ticket.run)
        asked = record is not None and record.asked is not None
        error = None if asked else Cancelled(f"run {run_id} ended cancelled, nobody asked")
        status = self._book.end(ticket.run, error=error, failed=not asked)
        if reply is not None:
            reply.set(
                "err",
                Cancelled(
                    f"carrier {self.num}: run {run_id} was cancelled",
                    handle=self.handle,
                    run=run_id,
                ),
            )
        return status

    def _next(self, done: _Ticket) -> None:
        """The current run is over: send the next queued one, unless the carrier is ending."""
        with self._state:
            if self.current is done:
                self.current = None
            if self.current is None and not self._closed:
                self._advance_locked()

    def _advance_locked(self) -> None:
        """Make the oldest still pending queued run current and send it. State lock held."""
        while self.queue:
            ticket = self.queue.popleft()
            record = self._book.find(ticket.run)
            if record is None or record.state != "pending":
                continue  # ended while it waited
            self._send_locked(ticket)
            return

    def _send_locked(self, ticket: _Ticket) -> None:
        """Make ``ticket`` current and queue its frame; an interrupt or a cancel asked meanwhile follows it. Lock held.

        A cancel asked before the run was current found nothing to cancel
        (``cancel_run`` is a no-op then), so it goes out here, right behind
        the run's frame. Under the same lock as ``cancel_run``: one of the
        two always sends it.
        """
        token = next(self._tokens)
        ticket.token = token
        self.current = ticket
        self._tickets[token] = ticket
        self._pending[token] = ticket.reply
        if ticket.kind == "exec":
            self._book.start(ticket.run)  # a teleport has no ack: it runs from here
        self._post((ticket.kind, token, ticket.take()))
        record = self._book.find(ticket.run)
        if record is not None and record.interrupted_at is not None:
            self._post(("interrupt", token))
        if record is not None and record.asked in _ENDING:
            self._post(("cancel", token))

    def _make_handle(self) -> CarrierHandle:
        """This carrier's handle, with as much of its identity as is known yet."""
        return self._handle_of(self.num, pid=self.pid, pgid=self.pgid, proc_start=self.proc_start)

    def _dispatch_failed(self, run: str, exc: BaseException) -> None:
        """A dispatched body raised. Nobody waits on it: log it, keep it on the status."""
        with self._state:
            self._errors.append((run, exc))
        log.error(
            "carrier %s (%s): run %s raised %s: %s",
            self.num,
            self.name,
            run,
            type(exc).__name__,
            exc,
            exc_info=exc,
        )

    def _abandon(self, error: Callable[[], CarrierGone]) -> None:
        """Fail everything still waiting, each with an error of its own; take no more runs."""
        with self._state:
            self._closed = True
            pending = list(self._pending.values())
            self._pending.clear()
            pending += [ticket.reply for ticket in self.queue]
        for reply in pending:
            reply.set("gone", error())
        if not self._ready.is_set():
            self._ready_error = error()
            self._ready.set()

    def _record(self, code: int | None) -> None:
        """The exit, once: code and cause, runs ended, group swept, books moved, then everyone woken.

        Runs on the reader thread, after the reap. The carrier's runs end in
        one step: the current one by the cause, the queued ones ``revoked``.
        The group is swept here, at the reap, while its id still means that
        group: whatever a body left behind gets SIGKILL. Then the pool is
        told, so the carrier drops out of its books and its status moves to
        the exited records, and only then are callers failed and the exit's
        waiters woken, so what they read next is current.
        """
        with self._state:
            if self._recorded:
                return
            self._recorded = True
            self._ended_at = time.time()
            self.exitcode = code
            self.cause = self._cause(code)
            self._closed = True
            self.current = None
            self._tickets.clear()
        # A stop that had to force the end: the carrier was killed, its run was stopped.
        ran = "stopped" if self._hint == "stopped" and self.cause == "killed" else self.cause
        self._book.end_carrier(self.handle, cause=ran)
        self._outbox.put(None)
        self._sweep()
        _live_discard(self)
        # Not ``proc.close()``: ``multiprocessing`` polls every child it
        # still lists from any thread's ``Process.start``, and a closed one
        # has no ``_popen`` to poll. The handle is dropped after this, and
        # the ``Process`` with it.
        for closing in (self.conn.close, self._watch.close):
            with contextlib.suppress(Exception):
                closing()
        if self._on_exit is not None:
            try:
                self._on_exit(self)
            except Exception:
                log.exception("carrier %s: recording its exit failed", self.num)
        self._abandon(self._gone)
        with self._state:
            for ticket in self.queue:
                ticket.take()  # never sent: its body goes with the carrier
            self.queue.clear()
            self._exited.set()
            waiters, self._exit_waiters = self._exit_waiters, []
        for loop, fut in waiters:
            with contextlib.suppress(RuntimeError):  # that loop is closed already
                loop.call_soon_threadsafe(_resolve, fut, None)

    def _cause(self, code: int | None) -> str:
        """Why the carrier ended: who started its end, else what the exit says.

        ``killed`` only when the pool signalled the end itself: a Kill, or a
        ladder that reached its SIGTERM rung. A signal the pool did not send
        (another process, the OOM killer) reads ``crashed``, so a caller can
        tell its own kill from a loss.
        """
        # A stop that sent no SIGKILL yet: a -9 came from outside.
        return cause_of(
            self._hint,
            code,
            started=self.started_at is not None,
            escalated=self._termed,
            outside_kill=code == -signal.SIGKILL,
        )

    def _gone(self) -> CarrierGone:
        return CarrierGone(
            f"carrier {self.num} is gone ({self.cause}, exit code {self.exitcode})",
            handle=self.handle,
            cause=self.cause,
            exitcode=self.exitcode,
        )

    # --- signals -----------------------------------------------------------

    def _leads_group(self) -> bool:
        """Whether the carrier leads a group of its own that we may signal.

        True only once the child reported it: before that a ``killpg`` on the
        child's group would be a ``killpg`` on ours. And never when the
        group is ours, however it came to be.
        """
        return self.pgid is not None and self.pgid == self.pid and self.pgid != os.getpgrp()

    def _signal(self, sig: int) -> None:
        """Send ``sig`` to the carrier: its whole group once it leads one, the pid alone before.

        Never blocks and never polls: a ``waitpid`` here would race the
        reaper for the exit code. A process known reaped is skipped; one that
        is gone but not reaped yet is a zombie, which a signal does not hurt
        and whose group still holds its leftovers.

        SIGKILL goes to the pid as well as the group. A carrier on its way
        out steps out of its group to sweep it (see ``_carrier``), and one
        held up after that (a thread a body left, an exit hook) is in no
        group this pool may signal: the last rung still has to end it.
        """
        if _reaped(self.proc):
            return
        grouped = self._leads_group()
        if grouped:
            with contextlib.suppress(OSError):
                os.killpg(self.pid, sig)
        if not grouped or sig == signal.SIGKILL:
            with contextlib.suppress(OSError):
                os.kill(self.pid, sig)

    def _sweep(self) -> None:
        """SIGKILL whatever is left in the carrier's group, now that the carrier itself is gone."""
        if self._leads_group():
            with contextlib.suppress(OSError):
                os.killpg(self.pid, signal.SIGKILL)

    def mark(self, hint: str) -> None:
        """Note who is ending this carrier, for its cause, and take no more runs.

        The stronger claim wins: a kill after a stop makes it ``killed``.
        """
        with self._state:
            self._closed = True
            if self._hint is None or _HINT_RANK[hint] > _HINT_RANK[self._hint]:
                self._hint = hint

    def send_stop(self, deadline: float) -> None:
        """The polite rung: the ``stop`` frame, once."""
        with self._state:
            sent, self._stop_sent = self._stop_sent, True
        if sent or self.exited:
            return
        self._post(("stop", deadline))

    def escalate(self, sig: int) -> None:
        """One of the ladder's signals. SIGTERM goes out once."""
        if sig == signal.SIGTERM:
            with self._state:
                sent, self._termed = self._termed, True
            if sent:
                return
        self._signal(sig)

    def kill_now(self, hint: str = "killed") -> None:
        """SIGKILL the carrier's group now. No wait: the reader records the exit."""
        self.mark(hint)
        self._signal(signal.SIGKILL)

    # --- its runs ------------------------------------------------------------

    def run_handle(self) -> RunHandle:
        """A new run handle on this carrier: its keys plus ``run``."""
        return self._ids.run(self.handle)

    def submit(self, ticket: _Ticket, *, record: bool) -> bool:
        """Take a run: send it now when idle, else queue it; whether it went out now.

        With ``record`` the run gets its handle here and its record opens in
        the same step, ``pending`` in the carrier's queue when it waits; a
        run coming from the pool queue already has both.

        Raises:
            CarrierGone: the carrier is ending or gone.
        """
        with self._state:
            if self._closed:
                raise self._refusal()
            ticket.num = self.num
            busy = self.current is not None or bool(self.queue)
            if record:
                ticket.run = self.run_handle()
                self._book.add(ticket.run, queue="carrier" if busy else None, data=ticket)
            if busy:
                self.queue.append(ticket)
                return False
            self._send_locked(ticket)
            return True

    def unqueue(self, ticket: _Ticket) -> bool:
        """Take a run off this carrier's queue; whether it was there (and so never started)."""
        with self._state:
            try:
                self.queue.remove(ticket)
            except ValueError:
                return False
            return True

    def interrupt_run(self, ticket: _Ticket) -> None:
        """Set the current run's flag in the child. A queued run gets it when it is sent."""
        with self._state:
            if self.current is ticket and ticket.token is not None and not self._recorded:
                self._post(("interrupt", ticket.token))

    def cancel_run(self, ticket: _Ticket) -> None:
        """Cancel the current run at its next await: a ``cancel`` frame, behind the run's own.

        It goes through the sender like every frame, so it can never
        overtake the run it names, whether the run's frame is still on its
        way or the run is already going. Never a signal: a body stuck in
        sync code does not see it, on any carrier. A no-op on a run that is
        not current; a run sent later with a cancel already asked gets its
        frame right behind it (``_send_locked``).
        """
        with self._state:
            if self.current is not ticket or ticket.token is None or self._recorded:
                return
            self._post(("cancel", ticket.token))

    def _refusal(self) -> CarrierGone:
        if self._recorded:
            return self._gone()
        return CarrierGone(
            f"carrier {self.num} is going away", handle=self.handle, cause=self._hint or "stopped"
        )

    # --- reads -------------------------------------------------------------

    @property
    def exited(self) -> bool:
        """Whether the exit is recorded: code and cause are in."""
        return self._recorded

    def status(self) -> CarrierStatus:
        """A snapshot of this carrier: its state, the run on it, the runs waiting on it."""
        with self._state:
            if self._recorded:
                state = "ended"
            elif self._hint is not None:
                state = "stopping"
            elif self.started_at is None:
                state = "pending"
            else:
                state = "running"
            errors = tuple(self._errors)
        run, queued = self._book.carrier_view(self.handle)
        return CarrierStatus(
            handle=self.handle,  # type: ignore[arg-type]
            state=state,
            cause=self.cause,
            exitcode=self.exitcode,
            run=run,  # type: ignore[arg-type]
            queued=queued,  # type: ignore[arg-type]
            errors=errors,
            started_at=self.started_at,
            ended_at=self._ended_at,
        )

    # --- waits ---------------------------------------------------------------

    def wait_ready(self, timeout: float | None) -> None:
        """Block until the child has entered its ctx, or blow up trying."""
        if not self._ready.wait(timeout):
            raise TimeoutError(f"carrier {self.num} did not come up in time")
        if self._ready_error is not None:
            raise self._ready_error

    def wait_exit(self, timeout: float | None = None) -> bool:
        """Block until the exit is recorded, at most ``timeout``; whether it is."""
        return self._exited.wait(timeout)

    def exit_future(self, loop: asyncio.AbstractEventLoop) -> asyncio.Future:
        """A future on ``loop`` that resolves once the exit is recorded.

        Registered under the state lock, so an exit landing between the
        check and the registration is not missed. ``drop`` it when done.
        """
        fut: asyncio.Future = loop.create_future()
        with self._state:
            if self._exited.is_set():
                fut.set_result(None)
            else:
                self._exit_waiters.append((loop, fut))
        return fut

    def drop(self, fut: asyncio.Future) -> None:
        """Forget an exit future nobody waits on any more."""
        with self._state:
            self._exit_waiters = [entry for entry in self._exit_waiters if entry[1] is not fut]

    async def await_exit(self, timeout: float | None = None) -> bool:
        """Wait for the exit record without holding a thread; whether it came in time."""
        fut = self.exit_future(asyncio.get_running_loop())
        try:
            done, _ = await asyncio.wait({fut}, timeout=timeout)
            return bool(done)
        finally:
            self.drop(fut)


def _resolve(fut: asyncio.Future, value: object) -> None:
    """Set ``fut`` unless its waiter already went away. Runs on ``fut``'s loop."""
    if not fut.done():
        fut.set_result(value)


def _reaped(proc: Process) -> bool:
    """Whether the process has been reaped, read off its ``Popen`` with no ``waitpid``.

    ``is_alive`` and ``exitcode`` both poll, and a poll losing the race to
    the reap on another thread reads ECHILD as "not mine", so neither is
    safe to ask from a path that only wants to know whether to signal. A
    closed ``Process`` has nothing left to signal either.
    """
    popen = getattr(proc, "_popen", None)
    return popen is None or popen.returncode is not None


def _code_of(proc: Process) -> int | None:
    """The exit code after a join, patient with a reap another thread got to first.

    ``multiprocessing`` polls every child of its own (``Process.start``,
    ``active_children``), so our ``waitpid`` can lose to one of those: it
    gets ECHILD, the winner stores the code on the shared ``Popen`` a moment
    later. A few reads cover that moment; a process still up reads None.
    """
    for _ in range(20):
        code = proc.exitcode
        if code is not None:
            return code
        time.sleep(0.001)
    return None


# --- the ladder ---------------------------------------------------------------


def _ladder(
    carriers: list[_Carrier], start: float, grace: float, rungs: tuple = _RUNGS
) -> Iterator[float]:
    """The rungs for ``handles``, all at once, under one budget from ``start`` (monotonic).

    Sends the ``stop`` frame to each, then yields the time the next rung is
    due; the driver waits until then or until every handle has exited, and
    the generator applies the rung to whoever is still up. The last yield is
    ``start + grace``, the end of the budget. Shared by the sync and async
    drivers, so both climb exactly the same ladder. ``_FORCED`` rungs skip
    the polite part: no ``stop`` frame, the signals only.
    """
    polite_end = time.time() + (start + POLITE * grace - time.monotonic())
    for carrier in carriers:
        carrier.mark("stopped")
        if rungs is _RUNGS:
            carrier.send_stop(polite_end)
    for share, sig in rungs:
        yield start + share * grace
        for carrier in carriers:
            if not carrier.exited:
                carrier.escalate(sig)
    yield start + grace


def _climb(carriers: list[_Carrier], start: float, grace: float, rungs: tuple = _RUNGS) -> None:
    """The ladder, waiting on threads' events. Returns by ``start + grace``."""
    for until in _ladder(carriers, start, grace, rungs):
        for carrier in carriers:
            left = until - time.monotonic()
            if left <= 0:
                break
            carrier.wait_exit(left)
        if all(carrier.exited for carrier in carriers):
            return


async def _aclimb(
    carriers: list[_Carrier], start: float, grace: float, rungs: tuple = _RUNGS
) -> None:
    """The ladder, awaiting exit futures on the loop. Returns by ``start + grace``.

    Nothing here blocks the loop: every wait is an ``asyncio.wait`` on
    futures the reader threads resolve. A cancellation raises out as is;
    the caller decides what that means for the processes.
    """
    loop = asyncio.get_running_loop()
    futs = [(carrier, carrier.exit_future(loop)) for carrier in carriers]
    try:
        for until in _ladder(carriers, start, grace, rungs):
            pending = [fut for _, fut in futs if not fut.done()]
            if not pending:
                return
            left = until - time.monotonic()
            if left > 0:
                await asyncio.wait(pending, timeout=left)
    finally:
        for carrier, fut in futs:
            carrier.drop(fut)


async def _until(check: Callable[[], bool], deadline: float) -> None:
    """Wait on the loop until ``check()`` or ``deadline`` (monotonic), in short steps."""
    while not check() and time.monotonic() < deadline:
        await asyncio.sleep(0.01)


# --- interpreter exit ---------------------------------------------------------

# Every handle whose process is not known to be gone, across all pools. The
# interpreter's exit SIGKILLs them: the carriers are not daemon processes, and
# ``multiprocessing`` would otherwise join each one with no bound.
_live: set[_Carrier] = set()
_live_lock = threading.Lock()


def _live_add(carrier: _Carrier) -> None:
    with _live_lock:
        _live.add(carrier)


def _live_discard(carrier: _Carrier) -> None:
    with _live_lock:
        _live.discard(carrier)


def _kill_all_at_exit() -> None:
    """SIGKILL every carrier group still up, no joins. The interpreter is leaving."""
    with _live_lock:
        carriers = list(_live)
    for carrier in carriers:
        carrier.kill_now("parent_died")


# Registered after ``multiprocessing.util`` registered its own, so it runs
# first: atexit is LIFO, and theirs joins every non-daemon child.
atexit.register(_kill_all_at_exit)


def _start_masked(proc: Process) -> None:
    """``proc.start()`` with SIGINT and SIGTERM masked, so the child inherits the mask.

    The child unblocks them once it leads its own group and has its
    handlers in. The resource tracker is brought up first, on purpose: its
    own spawn ends by *unblocking* these two signals on the calling thread
    (bpo-33613), which would undo the mask under a first launch.
    """
    with contextlib.suppress(Exception):
        _tracker.ensure_running()
    old = signal.pthread_sigmask(signal.SIG_BLOCK, _GUARD)
    try:
        proc.start()
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


class _Landing:
    """Where a launch on a thread meets its awaiter, so no carrier is lost between them.

    The thread lands the id under the lock; the awaiter abandons under the
    same lock. Whichever comes second kills the carrier: the thread when it
    finds the landing abandoned, the awaiter when it finds an id landed.
    """

    __slots__ = ("_abandoned", "_lock", "_num")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._abandoned = False
        self._num: int | None = None

    def land(self, num: int) -> bool:
        """Record the launched id; False when nobody is left to take it."""
        with self._lock:
            if self._abandoned:
                return False
            self._num = num
            return True

    def abandon(self) -> int | None:
        """Give up on the launch. An id that already landed is the caller's to kill."""
        with self._lock:
            self._abandoned = True
            return self._num


class ProcessPool(PoolFabric):
    """Carrier processes owned by one bracket; the fleet itself is the fabric.

    Provided once at the top of a tree, usually through the ``pool(...)``
    preset::

        Provide(ProcessPool, kwargs={"ctx": Literal(With(...)), "name": "nu", "limit": 4}, body=body)

    and from there the ``nustd.pool`` atoms over ``ProcessPoolRef`` (built
    by the ``mp`` facade and ops) address carriers and runs by handle: ``Launch`` takes a warm spare or spawns one, holds it and
    yields its carrier handle, ``Dispatch`` starts a run and yields its run
    handle, ``Teleport`` does request/reply, ``Revoke`` / ``Interrupt`` /
    ``Cancel`` / ``Stop`` / ``Kill`` end runs or carriers, ``Status`` and
    ``Wait`` read them. Bracket close stops every carrier still up, all at
    once, under one budget.

    A carrier runs one run at a time. Where a run goes:

    - ``carrier=`` a held carrier (from ``Launch``): it runs there, now when
      the carrier is idle, else ``pending`` in that carrier's queue, in order.
    - ``carrier=None``: the pool places it on a carrier of its own (a spare,
      or a fresh spawn), stopped once the run ends. Past ``limit`` carriers
      placed at once, it waits ``pending`` in the pool queue for one to end.

    Concurrency inside a carrier is nesting: hold a carrier whose ``ctx``
    opens another pool and send it short runs that dispatch into that pool.

    The pool of kind ``"mp"``, with every capability (see ``nustd.pool``).
    Verbs, per target:

    - ``revoke``: a run still in a queue never starts; False once it was
      sent to its carrier.
    - ``interrupt``: a run's ``RunSignal``; cooperative, nothing is raised.
    - ``cancel``: a ``cancel`` frame behind the run's own, on any carrier:
      the body is cancelled at its next await, its carrier serves on. It
      never overtakes the run, and a body stuck in sync code does not see
      it (``stop`` or ``kill`` end that one). A queued run ends there.
    - ``stop``: a run: interrupt, cancel at 60% of ``grace``; one still
      going at ``grace`` escalates on its carrier (SIGTERM, SIGKILL), held
      or placed, and the carrier is lost with cause ``killed``. A carrier:
      the ladder below. Either way its run ends ``stopped``, its queued runs
      ``revoked``.
    - ``kill``: SIGKILL the carrier's group (a run's carrier, held or
      placed); its run ends ``killed``, its queued runs ``revoked``.
    - ``status`` / ``kill`` on a handle another pool issued go to ``probe``
      / ``reap``, which check pid, start time and group first.

    Args:
        ctx: the bracket every carrier keeps open for its life. Shipped to
            the child, entered there, and torn down LIFO when the carrier
            stops. ``Launch`` can override it per carrier.
        name: the pool's name. Each carrier runs titled ``nu:{name}-{num}``.
        limit: the most carriers the pool places for its own runs at once;
            None for no bound. Runs past it wait in the pool queue. Held
            carriers are the caller's and do not count.
        grace: the whole budget for ending a carrier, and for the pool's
            close: the ``stop`` frame until 60% of it, then SIGINT, SIGTERM at
            80%, SIGKILL at 95%. ``Stop`` takes its own. Also how long a kill
            waits for the process to be reaped.
        spares: how many idle carriers to keep up, holding the pool's
            ``ctx``, so a ``Launch`` or a placed run takes one instead of
            waiting for a spawn. Refilled in the background, best effort.
        ready_timeout: how long a launch waits for the child to enter its ctx.
        ack_timeout: how long a dispatch that starts at once waits for the
            child to accept it.
        start_method: the ``multiprocessing`` start method. Only ``"spawn"``
            is accepted: the child gets a clean interpreter, and a forked one
            would carry every other carrier's pipe ends and sentinels along.
            ``ctx`` and every body travel through ``nu.lang.wire``
            (cloudpickle), so closures and locally defined classes go along.

    Notes:
        - Ids are monotonic and never reused, so a stale id reads as gone
          rather than as a different carrier. A run in the pool queue has its
          carrier's id reserved: its handle names the carrier it will get,
          and gains no pid until then.
        - Every method that waits has an async twin that never blocks the
          loop (``alaunch``, ``adispatch``, ``ateleport``, ``astop``,
          ``akill``, ``await_exit``, ``acleanup``). The sync ones block the
          calling thread, always bounded except for a ``teleport`` (which
          waits as long as its body runs, and its turn) and a ``wait`` with
          no timeout. ``status``, ``carriers``, ``revoke``, ``interrupt`` and
          ``cancel`` never wait and serve both.
        - Nothing outlives the bracket. Close refuses new runs, revokes the
          pool queue, waits for launches and stops in flight, runs the ladder
          on every carrier at once and returns by ``grace``. ``acleanup``
          does all that on the loop; a cancellation landing in it SIGKILLs
          every group and goes on up. A second Ctrl+C in the sync
          ``cleanup`` does the same.
        - Nothing outlives the host either. Every carrier leads its own
          process group and watches the parent: when the host is gone,
          however it went, the carrier ends its group itself.
        - A carrier that dies by itself is seen at once, through its exit
          watch, not its pipe: its run ends ``lost``, its queued runs
          ``revoked``, callers waiting fail with ``CarrierGone`` carrying
          cause and exit code, it drops out of ``carriers``, and its status
          stays readable.
    """

    kind: ClassVar[str] = "mp"
    capabilities: ClassVar[frozenset[str]] = frozenset(
        {"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate", "sync"}
    )

    def __init__(
        self,
        *,
        ctx: Bracket | None = None,
        name: str = "nu",
        limit: int | None = None,
        grace: float = 5.0,
        spares: int = 0,
        ready_timeout: float = 30.0,
        ack_timeout: float = 10.0,
        start_method: str = "spawn",
    ) -> None:
        if start_method != "spawn":
            msg = (
                f"ProcessPool only supports the 'spawn' start method, not {start_method!r}: "
                "a forked carrier inherits every other carrier's pipe ends and sentinels"
            )
            raise ValueError(msg)
        if limit is not None and limit < 1:
            msg = f"limit must be at least 1, got {limit}"
            raise ValueError(msg)
        self.ctx = ctx
        self.name = name
        self.limit = limit
        self.grace = grace
        self.spares = spares
        self.ready_timeout = ready_timeout
        self.ack_timeout = ack_timeout
        self.start_method = start_method
        self._nums = itertools.count()
        self.ids = Ids()
        # Every run, across every carrier. A record's ``data`` is its ``_Ticket``.
        self._book = RunBook(kept=_KEPT_EXITED)
        self._lock = threading.Lock()
        # Live carriers, spares included; ``_shelf`` is the spares' ids, in
        # the order they came up. A carrier being ended moves to ``_dying``
        # until its exit is recorded, and then to ``_records``. Not a
        # ``CarrierBook``: the close waits on these books through
        # ``_changed`` (launches in flight, carriers dying on other threads),
        # and an exited carrier keeps only its frozen status, not its
        # process handle and threads.
        self._carriers: dict[int, _Carrier] = {}
        self._shelf: list[int] = []
        # Spares between their spawn and the shelf: registered, not handed out.
        self._warming: set[int] = set()
        self._dying: dict[int, _Carrier] = {}
        self._records: collections.OrderedDict[int, CarrierStatus] = collections.OrderedDict()
        # Placement: how many carriers the pool placed for its own runs are
        # up or coming up, and the runs waiting for one (the pool queue).
        self._placed = 0
        self._pool_queue: collections.deque[_Ticket] = collections.deque()
        # Close against the threads a cancelled ``alaunch`` or a refill
        # leaves behind: a launch counts itself in between spawn and
        # registration, and ``cleanup`` waits on that through ``_changed``.
        self._changed = threading.Condition(self._lock)
        self._closed = False
        self._launching = 0
        self._filling = 0

    # --- lifecycle -------------------------------------------------------

    def setup(self, ctx: Context) -> None:
        """Start filling the spares shelf, if there is one. Nothing else to build."""
        self._refill()

    def cleanup(self) -> None:
        """Stop every carrier at once, launches and stops in flight included, within ``grace``.

        Closes the pool first, so no launch gets past this point. Then, all
        inside one budget: wait for launches between spawn and registration
        to land, run the ladder on every carrier (newest first, all in
        parallel), wait for carriers other threads are ending. Whatever is
        still up at the deadline has had its SIGKILL.

        A ``BaseException`` landing meanwhile (a second Ctrl+C) ends it the
        hard way: SIGKILL to every group still known, no waits, and the
        exception goes on up.
        """
        start = time.monotonic()
        end = start + self.grace
        try:
            with self._changed:
                self._closed = True
            self._revoke_pool_queue()
            with self._changed:
                self._changed.wait_for(
                    lambda: self._launching == 0, timeout=max(end - time.monotonic(), 0.0)
                )
                carriers = self._close_books()
            _climb(carriers, start, self.grace)
            with self._changed:
                self._changed.wait_for(
                    lambda: not self._dying, timeout=max(end - time.monotonic(), 0.0)
                )
                left = list(self._dying.values())
            for carrier in left:
                carrier.kill_now()
        except BaseException:
            self._kill_everything()
            raise

    async def acleanup(self) -> None:
        """Async ``cleanup``: the same ladder, on the loop, with no thread and no blocking.

        ``asyncio.to_thread(self.cleanup)`` would be the obvious shape and is
        the bug this avoids: a cancellation on the enclosing asyncio task raises out
        of the await at once and abandons the cleanup thread, leaving
        processes alive after the tree has completed. Here every wait is an
        await on exit futures, and a cancellation landing in one SIGKILLs
        every group the pool knows before it goes on up, so nothing is left
        running either way.
        """
        start = time.monotonic()
        end = start + self.grace
        try:
            with self._lock:
                self._closed = True
            self._revoke_pool_queue()
            await _until(lambda: self._launching == 0, end)
            with self._lock:
                carriers = self._close_books()
            await _aclimb(carriers, start, self.grace)
            await _until(lambda: not self._dying, end)
            with self._lock:
                left = list(self._dying.values())
            for carrier in left:
                carrier.kill_now()
        except BaseException:
            self._kill_everything()
            raise

    def _revoke_pool_queue(self) -> None:
        """The pool is closing: every run still in the pool queue ends ``revoked``."""
        with self._lock:
            waiting, self._pool_queue = list(self._pool_queue), collections.deque()
        self._book.revoke_queued(queue="pool")
        for ticket in waiting:
            ticket.take()  # never sent: the closed pool's book still keeps the ticket
            ticket.reply.set(
                "gone", PoolClosed("the pool closed before the run started", cause="stopped")
            )

    def _close_books(self) -> list[_Carrier]:
        """Move every live carrier to dying; every handle being ended, newest first. Lock held."""
        self._dying.update(self._carriers)
        self._carriers.clear()
        self._shelf.clear()
        self._warming.clear()
        return [self._dying[num] for num in sorted(self._dying, reverse=True)]

    def _kill_everything(self) -> None:
        """SIGKILL every process still known, with no waits. For an interrupted close."""
        with self._lock:
            self._closed = True
            known = [*self._carriers.values(), *self._dying.values()]
        for carrier in known:
            carrier.kill_now()

    # --- books -------------------------------------------------------------

    def _on_exit(self, carrier: _Carrier) -> None:
        """A carrier's exit is recorded (reader thread): off the books, into the records."""
        record = carrier.status()
        with self._changed:
            num = carrier.num
            if self._carriers.get(num) is carrier:
                del self._carriers[num]
            if self._dying.get(num) is carrier:
                del self._dying[num]
            if num in self._shelf:
                self._shelf.remove(num)
            self._warming.discard(num)
            self._keep(record)
            self._changed.notify_all()
        if carrier.placed:
            self._release()

    def _keep(self, record: CarrierStatus) -> None:
        """File an exited carrier's record, dropping the oldest past the bound. Lock held."""
        self._records[int(record.handle["num"])] = record  # type: ignore[typeddict-item]
        while len(self._records) > _KEPT_EXITED:
            self._records.popitem(last=False)

    def _find(self, num: object) -> tuple[_Carrier | None, CarrierStatus | None]:
        """The live handle for ``num``, or its exited record; both None if unknown."""
        with self._lock:
            carrier = self._carriers.get(num) or self._dying.get(num)  # type: ignore[call-overload]
            record = self._records.get(num) if carrier is None else None  # type: ignore[call-overload]
        return carrier, record

    def _target(self, num: object) -> _Carrier:
        """The live handle a request goes to. Gone ones raise ``CarrierGone``, unknown ones ``UnknownHandle``."""
        carrier, record = self._find(num)
        if carrier is not None:
            return carrier
        if record is not None:
            raise CarrierGone(
                f"carrier {num} is gone ({record.cause}, exit code {record.exitcode})",
                handle=record.handle,
                cause=record.cause,
                exitcode=record.exitcode,
            )
        raise UnknownHandle(num)

    def _ending(self, num: object) -> tuple[_Carrier | None, CarrierStatus | None]:
        """Take carrier ``num`` off the live books for an end; its handle, or its record if gone."""
        with self._lock:
            carrier = self._carriers.pop(num, None)  # type: ignore[call-overload]
            if carrier is not None:
                self._dying[carrier.num] = carrier
                if carrier.num in self._shelf:
                    self._shelf.remove(carrier.num)
            else:
                carrier = self._dying.get(num)  # type: ignore[call-overload]
            record = self._records.get(num) if carrier is None else None  # type: ignore[call-overload]
        return carrier, record

    # --- launch ------------------------------------------------------------

    def _take_spare(self) -> int | None:
        """A spare off the shelf, or None; the shelf refills behind it. No waits."""
        if self.spares <= 0:
            return None
        with self._lock:
            num = None
            while self._shelf:
                candidate = self._shelf.pop(0)
                carrier = self._carriers.get(candidate)
                if carrier is not None and not carrier.exited:
                    num = candidate
                    break
        self._refill()
        return num

    def _launch_cold(
        self, ctx: Bracket | None, *, spare: bool = False, num: int | None = None
    ) -> int:
        """Spawn a carrier, register it, wait for ``ready``, return its id.

        A ``spare`` counts as warming from its id on, so ``carriers`` never
        lists it; whoever launched it moves it to the shelf. ``num`` is an id
        reserved earlier (a run in the pool queue named it), else a new one.
        """
        bracket = self.ctx if ctx is None else ctx
        with self._changed:
            if self._closed:
                raise PoolClosed("the pool is closed", cause="stopped")
            if num is None:
                num = next(self._nums)
            self._launching += 1
            if spare:
                self._warming.add(num)
        try:
            return self._bring_up(num, bracket)
        except BaseException:
            if spare:
                with self._lock:
                    self._warming.discard(num)
            raise

    def _bring_up(self, num: int, bracket: Bracket | None) -> int:
        """``_launch_cold``'s rest, once the id is taken and counted as launching."""
        try:
            carrier = self._spawn(num, bracket)
        except BaseException:
            with self._changed:
                self._launching -= 1
                self._changed.notify_all()
            raise
        with self._changed:
            self._launching -= 1
            late = self._closed
            # Registered in the same step that counts the launch out, so
            # ``cleanup`` never sees the count at zero with this carrier
            # missing from the books. Closed meanwhile, it is ours to end.
            if carrier.exited:
                self._keep(carrier.status())  # gone before it was ever on the books
            elif late:
                self._dying[num] = carrier
            else:
                self._carriers[num] = carrier
            self._changed.notify_all()
        if late:
            carrier.kill_now()
            carrier.wait_exit(self.grace)
            raise PoolClosed("the pool is closed", cause="stopped")
        try:
            carrier.wait_ready(self.ready_timeout)
        except BaseException as exc:
            self._fail_launch(carrier, "init_failed" if isinstance(exc, Exception) else "killed")
            raise
        return num

    def _fail_launch(self, carrier: _Carrier, hint: str) -> None:
        """A carrier that did not come up: end it, unless a close already took it over."""
        with self._lock:
            owned = self._carriers.pop(carrier.num, None) is carrier
            if owned:
                self._dying[carrier.num] = carrier
        if owned:
            carrier.kill_now(hint)
            carrier.wait_exit(self.grace)

    def _spawn(self, num: int, bracket: Bracket | None) -> _Carrier:
        """Start carrier ``num``'s process and hand back its handle.

        Spawned with SIGINT and SIGTERM masked, and not as a daemon process,
        so its bodies may use ``multiprocessing`` themselves.
        """
        mp_ctx: BaseContext = _mp.get_context(self.start_method)
        title = f"nu:{self.name}-{num}"
        parent_conn, child_conn = mp_ctx.Pipe(duplex=True)
        proc = mp_ctx.Process(  # type: ignore[attr-defined]
            target=_pool_carrier_main,
            args=(child_conn, wire.dumps(bracket), title),
            name=title,
        )
        _start_masked(proc)
        child_conn.close()  # the parent keeps its end only
        try:
            return _Carrier(
                num,
                proc,
                parent_conn,
                ids=self.ids,
                handle_of=self._carrier_handle,
                name=title,
                on_exit=self._on_exit,
                book=self._book,
                on_run_end=self._on_run_end,
                grace=self.grace,
            )
        except BaseException:
            # Started, but with no handle nobody could ever reach it. No
            # group known yet, so the pid alone.
            with contextlib.suppress(Exception):
                proc.kill()
                proc.join(timeout=self.grace)
            with contextlib.suppress(Exception):
                parent_conn.close()
            raise

    def _refill(self) -> None:
        """Top the shelf back up to ``spares``, each launch on a daemon thread of its own."""
        if self.spares <= 0:
            return
        with self._lock:
            if self._closed:
                return
            missing = self.spares - len(self._shelf) - self._filling
            if missing <= 0:
                return
            self._filling += missing
        for _ in range(missing):
            threading.Thread(target=self._fill_one, name="nu-mp-pool-spare", daemon=True).start()

    def _fill_one(self) -> None:
        """Launch one spare and shelve it. Best effort: a failure here has nobody to raise at."""
        num: int | None = None
        try:
            num = self._launch_cold(None, spare=True)
        except BaseException:
            log.debug("a spare failed to come up", exc_info=True)
        finally:
            with self._lock:
                self._filling -= 1
                if num is not None:
                    self._warming.discard(num)
                    # A close meanwhile took the carrier over; it is ending it.
                    if not self._closed and num in self._carriers:
                        self._shelf.append(num)

    # --- targets -----------------------------------------------------------

    def _num_of(self, target: Handle) -> int:
        """The pool's own carrier id for ``target``, a carrier or run handle it issued.

        Raises:
            UnknownHandle: its keys name a carrier this num never was.
        """
        num = int(target["num"])
        # The keys must name one carrier: a carrier id this num never had is not ours.
        live, record = self._find(num)
        known = live.handle if live is not None else record.handle if record is not None else None
        if known is not None and known["carrier"] != target["carrier"]:
            raise UnknownHandle(target.id)
        return num

    def _ticket_of(self, run: RunHandle) -> _Ticket:
        """The ``_Ticket`` behind a run handle this pool issued."""
        self._num_of(run)
        record = self._book.find(run)
        if record is None or not isinstance(record.data, _Ticket):
            raise UnknownHandle(run.id)
        return record.data

    def _held(self, carrier: CarrierHandle) -> _Carrier:
        """The live carrier a ``carrier=`` names: one that was launched, not one the pool placed."""
        held = self._target(self._num_of(carrier))
        if held.placed:
            msg = (
                f"carrier {held.num} was placed by the pool for one run of its own; "
                "launch a carrier to send it runs"
            )
            raise PoolError(msg)
        return held

    def _carrier_handle(self, num: int, **identity: object) -> CarrierHandle:
        """Carrier ``num``'s handle: the one place one is built. JSON-safe.

        ``identity`` is what ``probe`` and ``reap`` check (``pid``, ``pgid``,
        ``proc_start``), as far as it is known; a run in the pool queue has
        its carrier's handle before the carrier exists, with none of it.
        """
        keys = {key: value for key, value in identity.items() if value is not None}
        title = f"nu:{self.name}-{num}"
        return self.ids.carrier(self.kind, num, pool=self.name, title=title, num=num, **keys)

    def _handle_of(self, num: int) -> dict[str, object]:
        """Carrier ``num``'s handle, live or from its record."""
        carrier, record = self._find(num)
        if carrier is not None:
            return carrier.handle.copy()
        if record is not None:
            return record.handle.copy()
        raise UnknownHandle(num)

    # --- launch ------------------------------------------------------------

    def _launch(self, ctx: Bracket | None) -> CarrierHandle:
        """A carrier held for the caller: a warm spare when there is one, else a fresh spawn.

        ``ctx`` overrides the pool's bracket for this carrier only, and a
        carrier with its own bracket is always spawned cold; ``None`` means
        "the pool's". Returns its handle once the child said ``ready``. A
        child that fails to come up is ended before the error propagates.
        """
        return self._handle_of(self._launch_num(ctx))  # type: ignore[return-value]

    def _launch_num(self, ctx: Bracket | None = None) -> int:
        if ctx is None:
            num = self._take_spare()
            if num is not None:
                return num
        return self._launch_cold(ctx)

    async def _alaunch(self, ctx: Bracket | None) -> CarrierHandle:
        """Async ``launch``: a spare at once, else spawn + wait for READY off-thread.

        Cancelling the await does not stop the thread, so the launch runs
        to its end there. A carrier that comes up with nobody left to take
        it is killed, by whichever side finishes second.
        """
        return self._handle_of(await self._alaunch_num(ctx))  # type: ignore[return-value]

    async def _alaunch_num(self, ctx: Bracket | None = None) -> int:
        if ctx is None:
            num = self._take_spare()
            if num is not None:
                return num
        landing = _Landing()
        try:
            return await asyncio.to_thread(self._launch_into, landing, ctx)
        except BaseException:
            num = landing.abandon()
            if num is not None:
                self._kill_nowait(num)
            raise

    def _launch_into(self, landing: _Landing, ctx: Bracket | None) -> int:
        """``launch`` on a thread, handing the id over through ``landing``."""
        num = self._launch_cold(ctx)
        if not landing.land(num):
            self._kill(self._handle_of(num))
        return num

    # --- placement: the pool queue and its limit --------------------------------

    def _job(
        self, kind: str, term: object, loop: asyncio.AbstractEventLoop | None = None
    ) -> _Ticket:
        """A new run of ``term``: the body through the wire now, so one that cannot ship fails here."""
        return _Ticket(kind, wire.dumps(term), _Reply(loop))

    def _slot(self, ticket: _Ticket) -> bool:
        """Take a placement slot for ``ticket``, or queue it in the pool queue; whether it got one.

        A queued run gets its carrier's id reserved and its record opened
        ``pending`` in the pool queue, in the same step.
        """
        with self._lock:
            if self._closed:
                raise PoolClosed("the pool is closed", cause="stopped")
            ticket.owns = True
            if self.limit is None or self._placed < self.limit:
                self._placed += 1
                return True
            num = next(self._nums)
            ticket.num = num
            ticket.run = self.ids.run(self._carrier_handle(num))
            self._book.add(ticket.run, queue="pool", data=ticket)
            self._pool_queue.append(ticket)
            return False

    def _claim(self, num: int) -> _Carrier:
        """Mark carrier ``num`` as placed by the pool; from here its exit frees the slot."""
        with self._lock:
            carrier = self._carriers.get(num)
            if carrier is not None:
                carrier.placed = True
        if carrier is None:
            self._target(num)  # gone meanwhile: raises CarrierGone
            raise CarrierGone(f"carrier {num} is going away", cause="stopped")
        return carrier

    def _release(self) -> None:
        """A placed carrier is gone (or never came): free its slot and start what waits."""
        with self._lock:
            self._placed -= 1
        self._pump()

    def _pump(self) -> None:
        """Start the pool queue's oldest runs while there are free slots, each on a thread."""
        starts: list[_Ticket] = []
        with self._lock:
            while (
                not self._closed
                and self._pool_queue
                and (self.limit is None or self._placed < self.limit)
            ):
                ticket = self._pool_queue.popleft()
                record = self._book.find(ticket.run)
                if record is None or record.state != "pending":
                    continue  # ended while it waited
                self._placed += 1
                starts.append(ticket)
        for ticket in starts:
            threading.Thread(
                target=self._start_queued, args=(ticket,), name="nu-mp-pool-place", daemon=True
            ).start()

    def _start_queued(self, ticket: _Ticket) -> None:
        """Bring up the carrier a run from the pool queue reserved, and send it there."""
        claimed = False
        try:
            num = self._launch_cold(None, num=ticket.num)
            carrier = self._claim(num)
            claimed = True
            record = self._book.find(ticket.run)
            if record is None or record.state != "pending" or record.asked in _ENDING:
                # Ended or asked to end on its way here: it never starts.
                self._book.end(ticket.run, failed=False)
                ticket.take()
                self._stop_quietly(num)
                return
            carrier.submit(ticket, record=False)
        except BaseException as exc:
            if not claimed:
                self._release()
            if self._book.end(ticket.run, error=exc, cause="init_failed") is not None:
                log.warning("run %s: its carrier did not come up: %s", ticket.run["run"], exc)
            ticket.take()
            ticket.reply.set("gone", exc if isinstance(exc, Exception) else PoolClosed(str(exc)))

    def _place(self, ticket: _Ticket) -> bool:
        """Place ``ticket`` on a carrier of its own, or queue it; whether it went out now."""
        if not self._slot(ticket):
            return False
        try:
            carrier = self._claim(self._launch_num())
        except BaseException:
            self._release()
            raise
        return carrier.submit(ticket, record=True)

    async def _aplace(self, ticket: _Ticket) -> bool:
        """Async ``_place``: the spawn runs off the loop."""
        if not self._slot(ticket):
            return False
        try:
            carrier = self._claim(await self._alaunch_num())
        except BaseException:
            self._release()
            raise
        return carrier.submit(ticket, record=True)

    # --- run work ----------------------------------------------------------

    def _dispatch(self, term: object, carrier: CarrierHandle | None) -> RunHandle:
        """Start a run of ``term`` and return its run handle.

        On a held ``carrier`` it starts now when the carrier is idle, else it
        waits pending in that carrier's queue. ``carrier=None`` places it on
        a carrier of its own, stopped once the run ends, or in the pool queue
        past ``limit``. A run that starts at once returns after the child
        acked it; a queued one returns at once, ``pending``. The body keeps
        running in the child afterwards; an error it raises later is logged
        and kept on the run's status and the carrier's. A caller that does
        not get the handle (no ack within ``ack_timeout``, or interrupted)
        could never reach the run, so it is cancelled for them.
        """
        ticket = self._job("dispatch", term)
        started = (
            self._held(carrier).submit(ticket, record=True)
            if carrier is not None
            else self._place(ticket)
        )
        if started:
            try:
                ticket.reply.wait(self.ack_timeout)
            except BaseException:
                self._abandon_run(ticket)
                raise
        return ticket.run.copy()

    async def _adispatch(self, term: object, carrier: CarrierHandle | None) -> RunHandle:
        """Async ``dispatch``: the reader thread wakes it on the ack, no thread is held meanwhile.

        A caller cancelled before it has the handle could never reach the
        run, so the pool cancels it for them; the same when the ack does not
        come in time.
        """
        ticket = self._job("dispatch", term, asyncio.get_running_loop())
        if carrier is not None:
            started = self._held(carrier).submit(ticket, record=True)
        else:
            started = await self._aplace(ticket)
        if started:
            try:
                await ticket.reply.await_(self.ack_timeout)
            except BaseException:
                self._abandon_run(ticket)
                raise
        return ticket.run.copy()

    def _teleport(self, term: object, carrier: CarrierHandle | None) -> object:
        """Run ``term`` and block for its value.

        On a held ``carrier`` it waits its turn behind the runs already
        there. ``carrier=None`` runs it on a carrier of its own, stopped
        after (waiting in the pool queue past ``limit``). Interrupted while
        it waits (a ``KeyboardInterrupt``), the run is cancelled too. A run
        ended by a ``cancel`` raises ``Cancelled``; a carrier gone meanwhile
        raises ``CarrierGone``.
        """
        ticket = self._job("exec", term)
        if carrier is not None:
            self._held(carrier).submit(ticket, record=True)
        else:
            self._place(ticket)
        try:
            return ticket.reply.wait(None)
        except BaseException:
            self._abandon_run(ticket)
            raise

    async def _ateleport(self, term: object, carrier: CarrierHandle | None) -> object:
        """Async ``teleport``: the reader thread wakes it, no thread is held meanwhile.

        Cancelling the await cancels the run: dropped from its queue, or
        cancelled in the child, where it unwinds through its own cleanup.
        The await does not wait for that.
        """
        ticket = self._job("exec", term, asyncio.get_running_loop())
        if carrier is not None:
            self._held(carrier).submit(ticket, record=True)
        else:
            await self._aplace(ticket)
        try:
            return await ticket.reply.await_()
        except BaseException:
            self._abandon_run(ticket)
            raise

    def _abandon_run(self, ticket: _Ticket) -> None:
        """Its caller is gone before the run could be reached: cancel it. Never blocks."""
        if ticket.run and self._book.ask(ticket.run, "cancelled") is not None:
            self._cancel_job(ticket)

    def _on_run_end(self, carrier: _Carrier, ticket: _Ticket, status: RunStatus | None) -> None:
        """A run ended (reader thread). A carrier the pool placed for it stops now."""
        if not carrier.placed:
            return
        threading.Thread(
            target=self._stop_quietly,
            args=(carrier.num,),
            name=f"nu-mp-pool-placed-{carrier.num}",
            daemon=True,
        ).start()

    def _stop_quietly(self, num: int) -> None:
        with contextlib.suppress(Exception):
            self._stop_carrier(num, self.grace)

    # --- run verbs ----------------------------------------------------------

    def _unqueue(self, ticket: _Ticket) -> bool:
        """Take a run off whichever queue holds it; whether it was waiting there."""
        with self._lock:
            if ticket in self._pool_queue:
                self._pool_queue.remove(ticket)
                return True
        if ticket.num is None:
            return False
        carrier, _ = self._find(ticket.num)
        return carrier is not None and carrier.unqueue(ticket)

    def _end_unqueued(self, ticket: _Ticket) -> RunStatus | None:
        """End a run taken off its queue ``revoked``: it never started. Its caller hears it."""
        status = self._book.end(ticket.run, exit="revoked")
        ticket.take()  # off its queue for good: its body is never sent
        ticket.reply.set(
            "err",
            Cancelled(f"run {ticket.run['run']} ended before it started", run=ticket.run["run"]),
        )
        return status

    def _revoke(self, run: RunHandle) -> bool:
        """Drop a pending run so it never starts; False once it was sent to its carrier.

        A run waits pending in the pool queue (past ``limit``) or on a busy
        held carrier.
        """
        ticket = self._ticket_of(run)
        if not self._unqueue(ticket):
            return False
        self._end_unqueued(ticket)
        return True

    async def _arevoke(self, run: RunHandle) -> bool:
        """Async ``revoke``; it never waits."""
        return self._revoke(run)

    def _interrupt(self, run: RunHandle) -> None:
        """Set a run's interrupt flag. Cooperative; never blocks.

        The body reads it with ``interrupted()`` and decides; a run that
        ends after it exits ``interrupted``. Nothing is raised into it: that
        is ``cancel``. A run still queued gets the flag set when it starts.
        A no-op on an ended run.
        """
        self._interrupt_job(self._ticket_of(run))

    async def _ainterrupt(self, run: RunHandle) -> None:
        """Async ``interrupt``; it never waits."""
        self._interrupt(run)

    def _cancel(self, run: RunHandle) -> None:
        """Cancel a run's body at its next await. Fire and forget; never blocks.

        A ``cancel`` frame through the carrier's sender, behind the run's
        own frame, so it never overtakes the run: an asyncio cancel in the
        child that unwinds through the body's ``finally`` blocks and leaves
        the carrier and its ctx alone. A body stuck in sync code does not
        see it, on any carrier; ``stop`` ends that one. A run still queued
        ends ``revoked`` there. It exits ``cancelled``; a ``Teleport``
        raises ``Cancelled``. A no-op on an ended run.
        """
        ticket = self._ticket_of(run)
        if self._book.ask(run, "cancelled") is None:
            return
        self._cancel_job(ticket)

    async def _acancel(self, run: RunHandle) -> None:
        """Async ``cancel``; it never waits."""
        self._cancel(run)

    def _interrupt_job(self, ticket: _Ticket) -> None:
        """Interrupt asked: the flag on the books, and in the child once the run is there."""
        if self._book.ask(ticket.run, "interrupted") is not None:
            self._carrier_of_job(ticket, lambda carrier: carrier.interrupt_run(ticket))

    def _stop_steps(self, ticket: _Ticket) -> dict[str, Callable[[], None]]:
        """The interrupt and the cancel the shared stop sequence sends to this run."""
        return {
            "interrupt": functools.partial(self._interrupt_job, ticket),
            "cancel": functools.partial(self._cancel_job, ticket),
        }

    def _cancel_job(self, ticket: _Ticket) -> None:
        """Cancel asked: end a queued run where it waits, else raise into it on its carrier."""
        if self._unqueue(ticket):
            self._end_unqueued(ticket)
            return
        self._carrier_of_job(ticket, lambda carrier: carrier.cancel_run(ticket))

    def _carrier_of_job(self, ticket: _Ticket, act: Callable[[_Carrier], None]) -> None:
        if ticket.num is None:
            return
        carrier, _ = self._find(ticket.num)
        if carrier is not None:
            act(carrier)

    # --- end carriers and runs ------------------------------------------------

    def _stop(self, target: Handle, grace: float | None) -> RunStatus | CarrierStatus:
        """End gracefully within ``grace`` (the pool's by default); the status after.

        A carrier: the ladder, the ``stop`` frame (its run is cancelled,
        ``finally`` blocks and the ctx teardown run, it exits 0), SIGINT to
        its group at 60% of ``grace``, SIGTERM at 80%, SIGKILL at 95%. Its
        run ends ``stopped``, its queued runs ``revoked``. Returns once it
        exited, and by ``grace`` either way.

        A run: a queued one ends ``revoked`` there; a running one is
        interrupted, then cancelled at 60% of ``grace``, then waited for.
        One still going then (stuck in sync code, or deaf to the cancel)
        escalates on its carrier, held or placed: SIGTERM, then SIGKILL. It
        ends ``stopped`` and the carrier is lost with cause ``killed``. A
        carrier the pool placed for a run that ended is stopped as usual.

        A carrier already gone answers its record at once. An id never
        launched raises ``UnknownHandle``. Interrupted midway (a
        ``KeyboardInterrupt``), a carrier gets SIGKILL before the exception
        goes on up.
        """
        budget = self.grace if grace is None else grace
        if isinstance(target, RunHandle):
            return self._stop_run(target, budget)
        return self._stop_carrier(self._num_of(target), budget)

    def _stop_carrier(self, num: int, grace: float, rungs: tuple = _RUNGS) -> CarrierStatus:
        carrier, record = self._ending(num)
        if carrier is None:
            if record is None:
                raise UnknownHandle(num)
            return record
        try:
            _climb([carrier], time.monotonic(), grace, rungs)
        except BaseException:
            carrier.kill_now()
            raise
        return carrier.status()

    def _stop_run(self, run: RunHandle, grace: float) -> RunStatus:
        end = time.monotonic() + grace
        ticket = self._ticket_of(run)
        if self._book.ask(run, "stopped") is None:
            return self._book.status(run)
        if self._unqueue(ticket):
            return self._end_unqueued(ticket) or self._book.status(run)
        stop_run(self._book, run, grace, **self._stop_steps(ticket))
        if ticket.num is not None and (ticket.owns or self._book.status(run).alive):
            self._stop_carrier(ticket.num, *self._after_run(run, end))
        return self._book.status(run)

    def _after_run(self, run: RunHandle, end: float) -> tuple[float, tuple]:
        """What a run's ``stop`` does to its carrier once its grace is spent: the budget and the rungs.

        A run still going escalates on its carrier, held or placed: the
        ladder's forced rungs (SIGTERM, then SIGKILL), so the run ends
        ``stopped`` and the carrier is lost with cause ``killed``. A placed
        carrier whose run ended is stopped as usual.
        """
        left = max(end - time.monotonic(), _MIN_LADDER)
        return left, _FORCED if self._book.status(run).alive else _RUNGS

    async def _astop(self, target: Handle, grace: float | None) -> RunStatus | CarrierStatus:
        """Async ``stop``: the same steps, awaited on the loop.

        Cancelled midway, a carrier gets SIGKILL and a run a cancel before
        the cancellation goes on up, so a cancelled stop never leaves either
        half-stopped.
        """
        budget = self.grace if grace is None else grace
        if isinstance(target, RunHandle):
            return await self._astop_run(target, budget)
        return await self._astop_carrier(self._num_of(target), budget)

    async def _astop_carrier(self, num: int, grace: float, rungs: tuple = _RUNGS) -> CarrierStatus:
        carrier, record = self._ending(num)
        if carrier is None:
            if record is None:
                raise UnknownHandle(num)
            return record
        try:
            await _aclimb([carrier], time.monotonic(), grace, rungs)
        except BaseException:
            carrier.kill_now()
            raise
        return carrier.status()

    async def _astop_run(self, run: RunHandle, grace: float) -> RunStatus:
        end = time.monotonic() + grace
        ticket = self._ticket_of(run)
        if self._book.ask(run, "stopped") is None:
            return self._book.status(run)
        if self._unqueue(ticket):
            return self._end_unqueued(ticket) or self._book.status(run)
        await astop_run(self._book, run, grace, **self._stop_steps(ticket))
        if ticket.num is not None and (ticket.owns or self._book.status(run).alive):
            await self._astop_carrier(ticket.num, *self._after_run(run, end))
        return self._book.status(run)

    def _kill(self, target: Handle) -> None:
        """SIGKILL a carrier's group now (a run's carrier, held or placed), and wait for the reap.

        No teardown runs: this is the rung for a carrier that will not stop.
        Its run ends ``killed``, the runs queued on it ``revoked``. A run
        that has not started (in the pool queue or on a busy held carrier)
        ends ``revoked`` and its carrier is left alone.
        Idempotent, and a no-op on a carrier already gone. Callers waiting
        on it fail with ``CarrierGone`` (cause ``killed``). A handle another
        pool issued goes to ``reap``.
        """
        carrier = self._kill_target(target)
        if carrier is not None:
            carrier.kill_now()
            carrier.wait_exit(self.grace)

    async def _akill(self, target: Handle) -> None:
        """Async ``kill``: SIGKILL now, then await the reap (up to ``grace``) on the loop.

        The signal is out before the first await, so a cancelled ``akill``
        has still killed the carrier; the reader thread records it.
        """
        carrier = self._kill_target(target)
        if carrier is not None:
            carrier.kill_now()
            await carrier.await_exit(self.grace)

    def _kill_target(self, target: Handle) -> _Carrier | None:
        """Take the carrier ``target`` names off the live books for a kill; its handle, if live."""
        if isinstance(target, RunHandle):
            ticket = self._ticket_of(target)
            if self._book.ask(target, "killed") is None:
                return None
            if self._unqueue(ticket):  # not started: it ends revoked, its carrier is left alone
                self._end_unqueued(ticket)
                return None
        carrier, _ = self._ending(self._num_of(target))
        return carrier

    def _kill_nowait(self, num: object) -> _Carrier | None:
        """SIGKILL carrier ``num`` and take it off the books; nothing waited for."""
        carrier, _ = self._ending(num)
        if carrier is not None:
            carrier.kill_now()
        return carrier

    # --- reads -------------------------------------------------------------

    def _status(self, target: Handle) -> RunStatus | CarrierStatus:
        """What the pool knows of a run or carrier, alive or gone. Never blocks.

        Readable for the last ``_KEPT_EXITED`` ended ones too. An id never
        issued here (or whose record was dropped) raises ``UnknownHandle``.
        """
        if isinstance(target, RunHandle):
            self._num_of(target)
            return self._book.status(target)
        num = self._num_of(target)
        carrier, record = self._find(num)
        if carrier is not None:
            return carrier.status()
        if record is not None:
            return record
        raise UnknownHandle(num)

    def _wait(self, target: Handle, timeout: float | None) -> RunStatus | CarrierStatus:
        """Block until a run or carrier has ended, at most ``timeout``; its status then.

        A carrier's exit is seen through the process itself, so a pipe a
        grandchild still holds open does not keep this waiting. On a timeout
        the status is returned as it stands. An unknown id raises
        ``UnknownHandle``.
        """
        if isinstance(target, RunHandle):
            self._num_of(target)
            return self._book.wait(target, timeout)
        num = self._num_of(target)
        carrier, record = self._find(num)
        if carrier is None:
            if record is None:
                raise UnknownHandle(num)
            return record
        carrier.wait_exit(timeout)
        return carrier.status()

    async def _await_exit(self, target: Handle, timeout: float | None) -> RunStatus | CarrierStatus:
        """Async ``wait``: no thread is held, the reader thread wakes it.

        Named apart from the sync one only because ``await`` is a keyword.
        Cancelling it just drops the waiter.
        """
        if isinstance(target, RunHandle):
            self._num_of(target)
            return await self._book.await_(target, timeout)
        num = self._num_of(target)
        carrier, record = self._find(num)
        if carrier is None:
            if record is None:
                raise UnknownHandle(num)
            return record
        await carrier.await_exit(timeout)
        return carrier.status()

    def carriers(self) -> list[CarrierHandle]:
        """The live held carriers, in launch order. Spares, placed and gone ones are not."""
        with self._lock:
            spares = {*self._shelf, *self._warming}
            live = sorted(
                num
                for num, carrier in self._carriers.items()
                if num not in spares and not carrier.placed
            )
            return [self._carriers[num].handle.copy() for num in live]

    # --- by handle, from any process -------------------------------------------

    @classmethod
    def probe(cls, handle: Handle) -> RunStatus | CarrierStatus:
        """What the OS says about an mp handle now, from any process.

        Alive when its pid exists, still has the start time the handle
        recorded, and still leads its group; else ended. A pid reused by
        another process reads ended. A run handle reads its carrier: an
        ended carrier means the run ended ``lost`` as far as anyone here
        can tell; a live one reads ``running``.
        """
        carrier = carrier_of(handle)
        alive = _same_process(carrier)
        if isinstance(handle, RunHandle):
            return RunStatus(
                handle=handle.copy(),
                state="running" if alive else "ended",
                exit=None if alive else "lost",
            )
        return CarrierStatus(handle=carrier, state="running" if alive else "ended")

    @classmethod
    def reap(cls, handle: Handle) -> None:
        """SIGKILL an mp handle's carrier group from any process, only if ``probe`` says it is that process."""
        carrier = carrier_of(handle)
        if _same_process(carrier):
            with contextlib.suppress(OSError):
                os.killpg(int(carrier["pgid"]), signal.SIGKILL)  # type: ignore[arg-type]
