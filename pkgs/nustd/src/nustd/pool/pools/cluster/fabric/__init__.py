"""``ActorPool``: the cluster pool, Ray actors as carriers.

The mirror of ``nustd.pool.pools.mp.ProcessPool`` on Ray. One ``Provide`` (the
``pool`` preset) owns the actors it provisions; the pool's verbs address
them, and the runs on them, by handle.

A carrier is one actor and runs one Nu at a time. Concurrency is the pool's:
many actors, one run each. Two places a run waits ``pending``:

- the pool queue: a run the pool places itself (``carrier=None``) gets an
  actor of its own, stopped once it is idle; past ``limit`` actors at once it
  waits here for a slot.
- a held carrier's queue: a run sent to a held actor (``launch``) while it is
  busy waits on it, oldest first. A ``Teleport`` to a busy held actor waits
  its turn the same way.

Driver-side shape, per carrier:

- a Ray actor (``_actor._Actor``), named
  ``nu-{pool name}-{owner}-c{n}`` in the pool's namespace, created with
  restarts off (``max_restarts=0``, ``max_task_retries=0``)
- a ``watch()`` call that never returns: it fails once the actor is gone,
  whoever ended it, and that failure is the end the pool records. Ray's
  stand-in for mp's exit watch.
- the hint of what this pool was asked to do to it (``stopped``,
  ``killed``, ``init_failed``), from which its cause is set: an end nobody
  here asked for (an outside ``ray.kill``, a lost node, the OOM killer) is
  ``crashed``.
- the run on it now, with a ``join`` call (dispatch) or an ``execute`` call
  (teleport) that returns when the body ends.

Every await on an actor call goes through one helper that, when the await is
cancelled, cancels the remote call too (``ray.cancel``), so cancelling a
``Teleport`` cancels the body where it runs. Ray refuses ``force=True`` for
actor calls, so a body stuck in sync code on the actor is not reached by a
cancel; ``kill`` is the answer there. The same helper gives up once the
carrier is recorded ended, so a call whose reply never comes releases its
caller with the carrier's end.

Ray gone under the pool (a ``ray.shutdown()``, or a new ``ray.init()`` after
it): the pool never calls Ray again, since any call would run Ray's auto-init,
a bare ``ray.init()`` that joins whatever cluster it finds or starts a new
one. Its live carriers are recorded ended (``crashed``, or ``init_failed``
for one not up yet), their runs ``lost``, their queues ``revoked``; a launch
raises ``CarrierGone`` (``init_failed``), a run sent to a carrier raises
``CarrierGone`` (``crashed``), and the close only ends the books. It is
noticed at the next verb, or within ``_POLL`` seconds.

Async only (``async_only``): every Ray call is awaited on the loop.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import functools
import itertools
import logging
import os
import time
from typing import TYPE_CHECKING, ClassVar

from nustd.pool.fabric import (
    LOST_CAUSES,
    Cancelled,
    CarrierBook,
    CarrierGone,
    CarrierHandle,
    CarrierRecord,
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
)

from ._actor import actor_class
from .resources import _CHILD_KILL, _child_kill_off


if TYPE_CHECKING:
    from collections.abc import Coroutine, Mapping

    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.pool.fabric import Handle, RunRecord


__all__ = ["ActorPool"]


_log = logging.getLogger("nustd.pool.pools.cluster")

# Ended carriers whose status stays readable.
_KEPT_ENDED = 1024
# The least time a forced end (a stop's or a kill's) waits for Ray to say its actor is gone.
_MIN_STOP = 0.5
# The share of a carrier's ``stop`` grace the actor's ``shutdown`` call may take.
_SHUTDOWN = 0.8
# How often an open pool checks that its Ray connection is still there.
_POLL = 0.5


def _ray() -> object:
    import ray

    return ray


def _actor_errors() -> tuple[type[BaseException], ...]:
    """Ray's errors for a call whose actor is gone."""
    from ray.exceptions import RayActorError

    return (RayActorError,)


def _cancel_ref(ref: object) -> None:
    with contextlib.suppress(Exception):
        _ray().cancel(ref)  # type: ignore[attr-defined]


def _shipped(obj: object) -> object:
    """``obj`` (a term or a ``ctx`` bracket) as the actor call's argument.

    Under Ray Client, ``(bytes, objects)`` for the actor to load: the client
    server loads every call argument before the actor sees it, outside its
    own error handling, so one that cannot load there would end the whole
    client connection. Bytes load anywhere; the actor loads the object
    itself, and its load error is the run's own (as an mp carrier's). What
    Ray Client must translate itself (an ``ObjectRef``, an actor handle, a
    remote function in ``obj``) is left out of the bytes and sent beside
    them, as Ray Client sends it, so it still reads on the actor.
    Otherwise ``obj`` itself: Ray's own serialization keeps an ``ObjectRef``
    in it readable on the actor and large buffers (numpy) out of band.
    """
    from ray.util.client import ray as client

    if not client.is_connected():
        return obj
    import io

    from ray.util.client.client_pickler import ClientPickler

    from nu.engine.collector import paused

    objects: list[object] = []

    class _Split(ClientPickler):
        def persistent_id(self, value: object) -> object:
            if super().persistent_id(value) is None:
                return None
            objects.append(value)
            return len(objects) - 1

    with io.BytesIO() as out, paused():
        _Split(None, out).dump(obj)
        return out.getvalue(), objects


async def _awaited(ref: object) -> object:
    return await ref  # type: ignore[misc]


_UNREAD = "?"
"""``_session`` when Ray is initialized but its connection could not be read now."""


def _session() -> str | None:
    """This process's Ray connection now; None without one. Never connects.

    The cluster's session and this driver's worker id: a driver's id comes
    from its job id, which a fresh cluster hands out again.
    """
    ray = _ray()
    if not ray.is_initialized():  # type: ignore[attr-defined]
        return None
    from ray.runtime_context import get_runtime_context  # not ray's auto-init wrapper

    with contextlib.suppress(Exception):
        context = get_runtime_context()
        return f"{context.get_session_name()}/{context.get_worker_id()}"
    return _UNREAD  # a read that failed (a Ray Client call): not a different connection


def _job_env_vars() -> dict:
    """The env vars of the runtime env this process's tasks and actors inherit ({} if unknown)."""
    from ray.runtime_context import get_runtime_context  # not ray's auto-init wrapper

    with contextlib.suppress(Exception):
        return dict(get_runtime_context().runtime_env.get("env_vars") or {})
    return {}


def _cause(hint: str | None, *, started: bool, escalated: bool) -> str:
    """Why an actor carrier ended: who started its end; an end nobody here asked for is ``crashed``.

    ``stopped`` and ``killed`` mean this pool ended it because it was
    asked to. A stop whose ``shutdown`` did not finish in time was forced:
    ``killed``. An actor that never came up is ``init_failed``.
    """
    if hint == "stopped":
        return "killed" if escalated else "stopped"
    if hint is not None:
        return hint
    return "crashed" if started else "init_failed"


def _client_address() -> str:
    """The ``ray://host:port`` this process's Ray Client session runs on; "" when it cannot be read.

    Read from Ray Client's own worker (its connection string), which Ray
    keeps but does not publish: "" if a Ray release moves it.
    """
    with contextlib.suppress(Exception):
        context = _ray().util.client.ray.get_context()  # type: ignore[attr-defined]
        conn = context.client_worker._conn_str
        if isinstance(conn, str) and conn:
            return conn if conn.startswith("ray://") else f"ray://{conn}"
    return ""


def _ray_address(ctx: Context) -> str:
    """The address a fresh driver connects to for this pool's actors ("" when unknown).

    Under Ray Client it is the address the client session runs on, whether
    a ``RayCluster`` or a bare ``ray.init("ray://...")`` opened it (the bound
    ``RayCluster``'s address when the session's cannot be read); otherwise
    the cluster's GCS address. "" leaves a handle that only this driver can
    ``probe`` and ``reap`` (another one must already be connected there).
    """
    ray = _ray()
    from .resources import RayCluster

    client = False
    with contextlib.suppress(Exception):
        client = bool(ray.util.client.ray.is_connected())  # type: ignore[attr-defined]
    if client:
        address = _client_address()
        if address:
            return address
        if ctx is not None and ctx.has(RayCluster):
            address = ctx.get(RayCluster).address
            if isinstance(address, str) and address.startswith("ray://"):
                return address
        return ""
    with contextlib.suppress(Exception):
        return str(ray.get_runtime_context().gcs_address or "")  # type: ignore[attr-defined]
    return ""


class _Item:
    """The pool's own slot on a run's record: what to send, and a teleport's turn."""

    __slots__ = ("term", "ticket", "turn")

    def __init__(self, ticket: int, term: object, turn: asyncio.Future | None = None) -> None:
        self.ticket = ticket
        self.term = term
        # A teleport waiting on a busy carrier: resolved when its turn comes,
        # failed when it never will.
        self.turn = turn


class _Carrier(CarrierRecord):
    """The driver's books on one actor.

    Attributes:
        actor: its Ray actor handle, from its creation until its end is recorded.
        hint: what this pool was asked to do to it (``stopped``, ``killed``,
            ``init_failed``), from which its cause is set.
        escalated: a stop had to force its end.
        killed: this pool sent the actor its ``ray.kill``.
        started: it came up (its ctx entered).
        slot: it holds one of the pool's ``limit`` slots.
        busy: the id of the run on it now, None when idle.
        ended: resolved once its end is recorded.
    """

    __slots__ = ("actor", "busy", "ended", "escalated", "hint", "killed", "slot", "started")

    def __init__(self, handle: CarrierHandle, *, held: bool) -> None:
        super().__init__(handle, held=held)
        self.actor: object = None
        self.hint: str | None = None
        self.escalated = False
        self.killed = False
        self.started = False
        self.slot = False
        self.busy: str | None = None
        self.ended: asyncio.Future = asyncio.get_running_loop().create_future()


class ActorPool(PoolFabric):
    """Ray actors owned by one bracket: the cluster pool, every cap but ``sync``.

    Provided once around the tree that uses it, usually through the
    ``cluster.pool(...)`` preset, inside a Ray connection (``RayCluster``,
    or a ``ray.init`` already made). The ``nustd.pool`` atoms over
    ``ActorPoolRef`` (built by the ``cluster`` facade and ops) then address
    carriers (actors) and runs by handle: ``Launch`` holds a carrier and yields its handle, ``Dispatch``
    ships a body to a held carrier (or to one of the pool's own,
    ``carrier=None``) and yields a run handle, ``Teleport`` does
    request/reply, ``Revoke`` / ``Interrupt`` / ``Cancel`` / ``Stop`` /
    ``Kill`` end runs or carriers, ``Status`` and ``Wait`` read them.
    Leaving the bracket revokes every queued run and stops every actor still
    up, all at once, within ``grace``.

    Verbs, per target:

    - ``revoke``: a pending run (in the pool queue or a held carrier's
      queue) never starts; False once it started.
    - ``interrupt``: a run's ``RunSignal``; cooperative, nothing is raised.
    - ``cancel``: a run's body is cancelled at its next await, on the actor.
      It never overtakes the run: a cancel that reaches the actor first is
      kept until the run opens. A body holding the actor's loop in sync
      code is not reached; ``stop`` or ``kill`` end that one.
    - ``stop``: a run: interrupt, cancel at 60% of ``grace``; one still
      going at ``grace`` escalates on its actor, held or placed: a forced
      end (``ray.kill``), the actor lost with cause ``killed``. A carrier:
      the actor's ``shutdown`` (its run cancelled, its ctx torn down) within
      80% of ``grace``, then ``ray.kill``. Either way its run ends
      ``stopped``, its queued runs ``revoked``.
    - ``kill``: ``ray.kill(no_restart=True)`` on the carrier (a run's
      carrier); its run ends ``killed``, its queued runs ``revoked``.
    - ``cancel``, ``stop`` and ``kill`` on a pending run revoke it.
    - ``status`` / ``kill`` on a handle another pool issued go to ``probe``
      / ``reap``, which look the actor up by name and id.

    Args:
        ctx: the bracket every actor keeps open for its life. Shipped to the
            actor, entered there, torn down when it stops; each actor holds
            its own. ``Launch`` can override it per carrier.
        limit: the most actors the pool places itself at once; None for no
            limit. Runs the pool places itself wait in the pool queue over
            it. Held actors (``Launch``) never count, and a launch never
            waits on it.
        name: the pool's name, part of every actor's name.
        grace: the budget for ending a carrier, and for the close.
        ready_timeout: how long a launch waits for the actor to be placed
            and to build its Context.
        ack_timeout: how long a dispatch waits for the actor to accept it.
        num_cpus: CPUs each actor reserves (Ray's default when None).
        num_gpus: GPUs each actor reserves.
        node: a node name; each actor is placed on that node (Ray's
            ``node:<name>`` resource).
        resources: custom Ray resources each actor reserves.
        namespace: the Ray namespace the actors are named in; the driver's
            when None.
        detached: actors outlive their driver (Ray's detached lifetime).
            Off by default: a non-detached actor dies with whoever created
            it, so nothing outlives the host, and nesting cascades.
        max_restarts: must be 0. A restarted actor comes back with a fresh
            Context and would read as alive; restarts belong to supervision.
        max_task_retries: must be 0, for the same reason.

    Notes:
        - Error isolation and crash isolation: each actor is its own
          process, so a body that crashes takes its actor and its run,
          nothing else; the runs queued on it end ``revoked``.
        - Nothing outlives the bracket. With ``detached=True`` an actor
          outlives a driver that dies without closing; ``reap`` by handle
          ends it from any driver.
        - A stream-rooted body cannot cross back; reduce it in the body.
        - Each actor runs with Ray's ``kill_child_processes_on_worker_exit``
          off, so an mp pool nested in one still reaps its bodies'
          subprocesses when the actor is killed. A ``RayCluster`` that starts
          a local Ray (``address="local"``) turns it off for the whole
          cluster. Anywhere else, unless the job's env vars or this driver's
          environment set ``RAY_kill_child_processes_on_worker_exit``, each
          actor carries it in a runtime env of its own, and Ray cannot hand
          such an actor one of its prestarted workers: every launch takes
          about 0.2 s more. A value the user set is kept.
    """

    kind: ClassVar[str] = "cluster"
    capabilities: ClassVar[frozenset[str]] = frozenset(
        {"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate"}
    )
    async_only: ClassVar[bool] = True

    def __init__(
        self,
        *,
        ctx: Bracket | None = None,
        limit: int | None = None,
        name: str = "nu",
        grace: float = 5.0,
        ready_timeout: float = 60.0,
        ack_timeout: float = 30.0,
        num_cpus: float | None = None,
        num_gpus: float | None = None,
        node: str | None = None,
        resources: Mapping[str, float] | None = None,
        namespace: str | None = None,
        detached: bool = False,
        max_restarts: int = 0,
        max_task_retries: int = 0,
    ) -> None:
        if max_restarts != 0 or max_task_retries != 0:
            msg = (
                "ActorPool keeps Ray's restarts off (max_restarts=0, max_task_retries=0): "
                "a restarted actor would come back with fresh state and read as alive; "
                "restarts belong to supervision"
            )
            raise ValueError(msg)
        if limit is not None and limit < 1:
            msg = f"ActorPool limit must be at least 1 or None, not {limit!r}"
            raise ValueError(msg)
        self.ctx = ctx
        self.limit = limit
        self.name = name
        self.grace = grace
        self.ready_timeout = ready_timeout
        self.ack_timeout = ack_timeout
        self.num_cpus = num_cpus
        self.num_gpus = num_gpus
        self.node = node
        self.resources = dict(resources or {})
        self.namespace = namespace
        self.detached = detached
        self.ids = Ids()
        self._book = RunBook()
        self._carriers: CarrierBook[_Carrier] = CarrierBook(self._book, kept=_KEPT_ENDED)
        self._tickets = itertools.count()
        self._used = 0
        self._slot_waiters: collections.deque[asyncio.Future] = collections.deque()
        self._bg: set[asyncio.Task] = set()
        self._closed = False
        self._address = ""
        self._ns = ""
        self._session: str | None = None

    def __repr__(self) -> str:
        return f"ActorPool(name={self.name!r}, limit={self.limit!r}, owner={self.ids.owner!r})"

    # --- lifecycle -------------------------------------------------------------

    async def asetup(self, ctx: Context) -> None:
        """Check the Ray connection and read the namespace and address the handles carry."""
        ray = _ray()
        if not ray.is_initialized():  # type: ignore[attr-defined]
            msg = (
                "ActorPool needs a Ray connection: provide cluster.RayCluster around it, "
                "or call ray.init first"
            )
            raise RuntimeError(msg)
        self._ns = self.namespace or str(ray.get_runtime_context().namespace)  # type: ignore[attr-defined]
        self._address = _ray_address(ctx)
        self._session = _session()
        self._spawn(self._poll_ray())

    async def acleanup(self) -> None:
        """Revoke every queued run and stop every actor still up, all at once, within ``grace``.

        A cancellation landing here kills every actor before it goes on up.
        """
        self._closed = True
        closed = PoolClosed(f"the cluster pool {self.name!r} closed", cause="stopped")
        while self._slot_waiters:
            fut = self._slot_waiters.popleft()
            if not fut.done():
                fut.set_exception(closed)
        self._fail_turns(self._book.revoke_queued(), closed)
        self._ray_gone()
        live = self._carriers.live()
        try:
            await asyncio.gather(
                *(self._astop_carrier(w, self.grace) for w in live), return_exceptions=True
            )
        except BaseException:
            for w in live:
                self._kill_now(w, "killed")
            raise
        finally:
            for w in self._carriers.live():
                self._kill_now(w, "killed")
                self._carrier_ended(w)
            for task in list(self._bg):
                task.cancel()
            if self._bg:
                await asyncio.wait(set(self._bg), timeout=1.0)

    # --- books -------------------------------------------------------------------

    def _spawn(self, coro: Coroutine) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(coro)
        self._bg.add(task)
        task.add_done_callback(self._bg.discard)
        return task

    def _off_ray(self) -> bool:
        """Whether this pool's Ray connection is gone, with nothing recorded (see ``_ray_gone``)."""
        if self._session is None:
            return False
        now = _session()
        if now == _UNREAD:  # unknown is not gone: Ray is initialized
            return False
        if self._session == _UNREAD:  # first read failed at setup: take this one
            self._session = now
            return now is None
        return now != self._session

    def _ray_gone(self) -> bool:
        """Whether this pool's Ray connection is gone; if so, its live carriers are recorded ended.

        Gone: Ray is not initialized, or was initialized again (another
        connection than the pool's). The pool then never calls Ray: a call
        would auto-init a bare ``ray.init()``, or hit a stranger's session.
        """
        if not self._off_ray():
            return False
        for w in self._carriers.live():
            self._carrier_ended(w)
        return True

    async def _poll_ray(self) -> None:
        """Notice Ray gone while nothing calls it, so callers parked on an actor are released."""
        while not self._ray_gone():
            await asyncio.sleep(_POLL)

    def _cancel(self, ref: object) -> None:
        """Cancel the remote call of ``ref``, unless Ray is gone."""
        if not self._ray_gone():
            _cancel_ref(ref)

    async def _call(
        self, w: _Carrier, method: str, *args: object, timeout: float | None = None
    ) -> object:
        """Call the actor method ``method`` of ``w`` and await its reply.

        A cancel or a timeout of the await cancels the remote call too. This
        is the cancel fix: without the ``ray.cancel`` an actor coroutine whose
        caller went away runs on to its end. ``w`` recorded ended first (its
        reply may never come) raises ``CarrierGone``, as does Ray gone, with
        no call made (an ended carrier no longer holds its actor).
        """
        return await self._reply(w, self._remote(w, method, *args), timeout=timeout)

    def _remote(self, w: _Carrier, method: str, *args: object) -> object:
        """Call the actor method ``method`` of ``w``; its ref.

        ``CarrierGone`` with no call made when Ray is gone or ``w`` holds no
        actor (an ended carrier no longer holds its actor).
        """
        if self._ray_gone() or w.actor is None:
            raise self._gone_error(w)
        return getattr(w.actor, method).remote(*args)

    async def _reply(self, w: _Carrier, ref: object, *, timeout: float | None = None) -> object:
        """Await the reply of ``ref``, a call to ``w``: see ``_call``."""
        call = asyncio.ensure_future(_awaited(ref))
        try:
            done, _ = await asyncio.wait(
                {call, w.ended}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED
            )
        except asyncio.CancelledError:
            call.cancel()
            self._cancel(ref)
            raise
        if call in done:
            return call.result()
        call.cancel()
        self._cancel(ref)
        if not done:
            raise asyncio.TimeoutError
        raise self._gone_error(w)

    def _fire(self, w: _Carrier, method: str, *args: object) -> None:
        """Call the actor method ``method`` of ``w`` with nobody waiting, so its error is not left unhandled.

        The call is made now, in order with the caller's; none when Ray is
        gone or ``w`` holds no actor (not created yet, or ended).
        """
        if self._ray_gone() or w.actor is None:
            return
        ref = getattr(w.actor, method).remote(*args)

        async def quietly() -> None:
            try:
                await ref  # type: ignore[misc]
            except asyncio.CancelledError:
                self._cancel(ref)
                raise
            except Exception:  # noqa: S110 - nobody waits on it
                pass

        self._spawn(quietly())

    def _check_open(self) -> None:
        if self._closed:
            msg = f"the cluster pool {self.name!r} is closed"
            raise PoolClosed(msg, cause="stopped")

    def _find(self, target: Handle) -> tuple[_Carrier | None, CarrierStatus | None]:
        """The live carrier a handle of this pool names (a run's, for a run handle), or its record."""
        found = self._carriers.find(str(target["carrier"]))
        if found is None:
            return None, None
        if found.state == "ended":
            return None, found.status(self._book)
        return found, None

    def _gone_error(self, w: _Carrier, what: str = "is gone") -> CarrierGone:
        # Not recorded yet (its end not seen yet): the cause its end will have.
        cause = w.cause or _cause(w.hint, started=w.started, escalated=w.escalated)
        return CarrierGone(f"cluster carrier {w.id} {what} ({cause})", handle=w.handle, cause=cause)

    async def _call_error(self, w: _Carrier, exc: Exception) -> Exception | None:
        """The error a run on ``w`` ends with when its call failed and Ray did not say the actor is gone.

        Ray fails such a call around the body, not in it: a term that cannot
        load on the actor (raised as the load's own error, as mp does), a
        value that cannot be pickled back ("result is not sendable", as mp
        says), a reply that cannot load here. Any other error of Ray's own (a
        worker or a node lost) waits for the watch; None when ``w`` turned
        out gone, and its end has recorded the run's.
        """
        from ray.exceptions import RayError, RaySystemError, RayTaskError

        if isinstance(exc, RayTaskError):
            cause = exc.cause
            if isinstance(cause, RaySystemError) and isinstance(cause.client_exc, Exception):
                return cause.client_exc
            return RuntimeError(f"result is not sendable: {cause}")
        if isinstance(exc, RaySystemError):
            what = exc.client_exc
            if isinstance(what, BaseException):
                what = f"{type(what).__name__}: {what}"
            return RuntimeError(
                f"a reply from cluster carrier {w.id} cannot be loaded here: {what}"
            )
        if isinstance(exc, RayError) and (w.actor is not None or w.state == "ended"):
            await asyncio.wait({w.ended}, timeout=self.grace)
            if w.state == "ended":
                return None
        return exc

    def _target(self, target: CarrierHandle) -> _Carrier:
        """A live carrier to send a run to."""
        w, record = self._find(target)
        if w is None:
            if record is None:
                raise UnknownHandle(target.id)
            raise CarrierGone(
                f"cluster carrier {record.id} is gone ({record.cause})",
                handle=record.handle,
                cause=record.cause,
            )
        if not w.held:
            msg = (
                f"carrier {w.id} was placed by the pool for one run of its own; "
                "launch a carrier to send it runs"
            )
            raise PoolError(msg)
        if w.state != "running":
            raise self._gone_error(w, "is ending")
        return w

    # --- slots: the limit ---------------------------------------------------------

    def _take_slot(self) -> bool:
        """Take a slot now if one is free and nobody waits for one; whether it was taken."""
        if self.limit is None or (self._used < self.limit and not self._slot_waiters):
            self._used += 1
            return True
        return False

    async def _acquire(self, w: _Carrier) -> None:
        """Wait for a slot for ``w``, in arrival order. Raises ``PoolClosed`` when the pool closes."""
        self._check_open()
        if not self._take_slot():
            fut = asyncio.get_running_loop().create_future()
            self._slot_waiters.append(fut)
            try:
                await fut
            except BaseException:
                if fut.done() and not fut.cancelled() and fut.exception() is None:
                    self._release()  # handed a slot as the wait was cancelled
                else:
                    with contextlib.suppress(ValueError):
                        self._slot_waiters.remove(fut)
                raise
        w.slot = True
        if w.state == "ended":
            # Ended while it waited (a kill or stop of its carrier): nothing frees it later.
            self._free_slot(w)
            raise self._gone_error(w)

    def _free_slot(self, w: _Carrier) -> None:
        """Give back ``w``'s slot if it holds one; the one way a slot is freed, idempotent."""
        if w.slot:
            w.slot = False
            self._release()

    def _release(self) -> None:
        """Give a slot back, to the oldest waiter when there is one."""
        self._used -= 1
        while self._slot_waiters:
            fut = self._slot_waiters.popleft()
            if not fut.done():
                self._used += 1
                fut.set_result(None)
                return

    # --- carriers: ends -------------------------------------------------------------

    def _new_carrier(self, *, held: bool) -> _Carrier:
        """Book a carrier (no actor yet): its handle is known before it is placed."""
        n = self.ids.next()
        actor_name = f"nu-{self.name}-{self.ids.owner}-c{n}"
        handle = self.ids.carrier(
            self.kind,
            n,
            pool=self.name,
            name=actor_name,
            namespace=self._ns,
            detached=self.detached,
            address=self._address,
            actor_id="",
            node_id="",
        )
        return self._carriers.add(_Carrier(handle, held=held))

    def _fail_turns(self, statuses: list[RunStatus], exc: BaseException) -> None:
        """Fail the turn of every teleport among ``statuses`` still waiting for one."""
        for status in statuses:
            record = self._book.find(status.handle)
            item = record.data if record is not None else None
            if isinstance(item, _Item) and item.turn is not None and not item.turn.done():
                item.turn.set_exception(exc)

    def _carrier_ended(self, w: _Carrier) -> None:
        """Record ``w``'s end once: its cause, its run's end, its queue revoked, its slot freed."""
        if w.state == "ended":
            return
        # An end recorded here is not always one seen: the actor may only be out
        # of reach (a network blip). No verb reaches an ended carrier: end it now,
        # and let go of its handle, which the ended record would keep for good.
        self._end_actor(w)
        w.actor = None
        cause = _cause(w.hint, started=w.started, escalated=w.escalated)
        gone = CarrierGone(
            f"cluster carrier {w.id} is gone ({cause})", handle=w.handle, cause=cause
        )
        # A stop that had to force the end: the carrier was killed, its run was stopped.
        ran = "stopped" if w.hint == "stopped" and cause == "killed" else cause
        ended = self._carriers.end(
            w, cause, runs_by=ran, error=gone if cause in LOST_CAUSES else None
        )
        if ended is None:
            return
        self._fail_turns(ended, gone)
        w.busy = None
        self._free_slot(w)
        if not w.ended.done():
            w.ended.set_result(None)

    async def _watch(self, w: _Carrier) -> None:
        """Wait on the actor's ``watch`` call; its failure is the actor's end, recorded here.

        Out of reach is not gone (``ActorUnavailableError``, a network blip):
        the actor is killed, as its run's calls may or may not have run, and
        watched again until Ray says it is gone.
        """
        from ray.exceptions import ActorUnavailableError

        # No actor held: its end was recorded elsewhere (the close), nothing to watch.
        while not self._ray_gone() and w.actor is not None:
            ref = w.actor.watch.remote()  # type: ignore[attr-defined]
            try:
                await ref
            except asyncio.CancelledError:
                self._cancel(ref)
                raise
            except ActorUnavailableError:
                self._ending(w)
                await asyncio.sleep(_POLL)
                continue
            except BaseException:  # noqa: S110 - any other failure means the actor is gone
                pass
            self._carrier_ended(w)
            return

    def _ending(self, w: _Carrier) -> None:
        """``w`` takes no more runs, and its actor is sent its kill; the watch records the end."""
        if w.state in ("pending", "running"):
            w.state = "stopping"
        self._end_actor(w)

    async def _await_end(self, w: _Carrier, timeout: float) -> None:
        """Wait, at most ``timeout``, for the watch to see ``w``'s actor gone and record its end.

        Never records an end itself: past ``timeout`` the carrier stays
        ``stopping`` until Ray says its actor is gone (a kill that has not
        landed yet, Ray's GCS down). A carrier still running (its call
        failed with Ray's actor error) is ended first. One a stop is ending
        gracefully is left to that stop.
        """
        if w.state == "running":
            self._ending(w)
        if not w.ended.done() and w.actor is not None:
            await asyncio.wait({w.ended}, timeout=max(timeout, 0.0))

    def _end_actor(self, w: _Carrier) -> None:
        """``ray.kill`` ``w``'s actor, once."""
        if w.actor is None or w.killed or self._off_ray():  # Ray gone: no call, it went with it
            return
        w.killed = True
        with contextlib.suppress(Exception):
            _ray().kill(w.actor, no_restart=True)  # type: ignore[attr-defined]

    def _kill_now(self, w: _Carrier, hint: str) -> None:
        """``ray.kill`` the actor now; the watch records the end."""
        if self._ray_gone() or w.state == "ended":
            return
        if w.hint in (None, "stopped"):
            w.hint = hint
        w.state = "stopping"
        if w.actor is None:
            self._carrier_ended(w)
            return
        self._end_actor(w)

    def _options(self, actor_name: str) -> dict[str, object]:
        options: dict[str, object] = {
            "name": actor_name,
            "namespace": self._ns,
            "max_restarts": 0,
            "max_task_retries": 0,
        }
        if self.detached:
            options["lifetime"] = "detached"
        if self.num_cpus is not None:
            options["num_cpus"] = self.num_cpus
        if self.num_gpus is not None:
            options["num_gpus"] = self.num_gpus
        resources = dict(self.resources)
        if self.node is not None:
            # A sliver of the node's own resource, so any number of actors fit there.
            resources[f"node:{self.node}"] = 0.001
        if resources:
            options["resources"] = resources
        if (
            _CHILD_KILL not in os.environ
            and _CHILD_KILL not in _job_env_vars()
            and not _child_kill_off()
        ):
            # Ray merges these env vars into the job's own, per key.
            options["runtime_env"] = {"env_vars": {_CHILD_KILL: "0"}}
        return options

    # --- carriers: launch ------------------------------------------------------------

    async def _alaunch(self, ctx: Bracket | None) -> CarrierHandle:
        """Provision an actor, hold it, wait until it built its Context from ``ctx``; its handle.

        ``ctx`` overrides the pool's. A held actor does not count toward
        ``limit`` and never waits on it. An actor that is not placed and
        ready within ``ready_timeout``, or whose ``ctx`` raised, is killed
        and raises ``CarrierGone`` with cause ``init_failed``; one stopped
        or killed as it comes up raises it with that cause. Caught by the
        pool's close, it returns the handle, which reads ended (``stopped``),
        as the mp and thread pools do. Cancelled midway, the actor is killed
        before the cancellation goes on up.
        """
        self._check_open()
        w = self._new_carrier(held=True)
        try:
            await self._provision(w, ctx)
        except PoolClosed:
            if not self._closed:
                raise
        return w.handle.copy()

    async def _provision(self, w: _Carrier, ctx: Bracket | None) -> None:
        """Create ``w``'s actor and wait until it is ready; ``CarrierGone`` (``init_failed``) if not."""
        handle = w.handle
        if self._ray_gone():
            msg = f"cluster carrier {w.id} did not start: the pool's Ray connection is gone"
            raise CarrierGone(msg, handle=handle, cause="init_failed")
        try:
            w.actor = actor_class().options(**self._options(str(handle["name"]))).remote()  # type: ignore[attr-defined]
        except Exception as exc:
            self._kill_now(w, "init_failed")  # no actor: ends it now, its slot freed
            raise CarrierGone(
                f"cluster carrier {w.id} could not be created: {exc}",
                handle=handle,
                cause="init_failed",
            ) from exc
        self._spawn(self._watch(w))
        bracket = self.ctx if ctx is None else ctx
        try:
            kind, info = await self._call(w, "start", _shipped(bracket), timeout=self.ready_timeout)  # type: ignore[misc]
        except BaseException as exc:
            # A stop or a kill that ended it as it came up keeps its own cause.
            self._kill_now(w, w.hint or "init_failed")
            if isinstance(exc, asyncio.CancelledError):
                raise
            await self._await_end(w, self.grace)
            if self._closed:
                msg = f"the cluster pool {self.name!r} closed while launching"
                raise PoolClosed(msg, handle=handle, cause="stopped") from exc
            if isinstance(exc, asyncio.TimeoutError):
                msg = f"cluster carrier {w.id} was not ready within {self.ready_timeout}s"
                raise CarrierGone(msg, handle=handle, cause="init_failed") from exc
            cause = w.cause or _cause(w.hint, started=False, escalated=w.escalated)
            raise CarrierGone(
                f"cluster carrier {w.id} did not start ({cause}): {exc}", handle=handle, cause=cause
            ) from exc
        if kind != "ready":
            self._kill_now(w, "init_failed")
            await self._await_end(w, self.grace)
            raise CarrierGone(
                f"cluster carrier {w.id} init failed: {info!r}", handle=handle, cause="init_failed"
            ) from info  # type: ignore[misc]
        handle["actor_id"] = str(info["actor_id"])  # type: ignore[index]
        handle["node_id"] = str(info["node_id"])  # type: ignore[index]
        w.started = True
        w.started_at = float(info["started_at"])  # type: ignore[index]
        if w.state == "pending":
            w.state = "running"
        if self._closed:
            await self._astop_carrier(w, self.grace)
            msg = f"the cluster pool {self.name!r} closed while launching"
            raise PoolClosed(msg, handle=handle, cause="stopped")

    def carriers(self) -> list[CarrierHandle]:
        """The live held carrier handles, in launch order. Actors the pool placed itself are not."""
        return [w.handle.copy() for w in self._carriers.held() if w.started and w.state != "ended"]

    # --- runs: one at a time on a carrier ------------------------------------------------

    def _busy(self, w: _Carrier) -> bool:
        return w.busy is not None or bool(self._book.queued(w.handle, queue="carrier"))

    def _take(self, w: _Carrier, run: RunHandle) -> bool:
        """Make ``run`` the one on ``w``; False when it is no longer live (revoked)."""
        if not self._book.start(run):
            return False
        w.busy = run.id
        return True

    def _done_on(self, w: _Carrier, rid: str) -> None:
        """``rid`` left ``w``: start the next run queued on it, or stop an idle carrier of the pool's own."""
        if w.busy == rid:
            w.busy = None
        self._pump(w)

    def _pump(self, w: _Carrier) -> None:
        if w.busy is not None or w.state != "running":
            return
        for record in self._book.queued(w.handle, queue="carrier"):
            if not self._take(w, record.handle):
                continue
            item: _Item = record.data  # type: ignore[assignment]
            if item.turn is not None:
                if not item.turn.done():
                    item.turn.set_result(None)
            else:
                self._spawn(self._send_quietly(w, record.handle, item))
            return
        if not w.held:
            self._spawn(self._stop_quietly(w))

    async def _send(self, w: _Carrier, run: RunHandle, item: _Item) -> None:
        """Ship a started run's body to ``w`` and wait for the ack; then join it in the background."""
        rid = run.id
        ref = None
        try:
            ref = self._remote(w, "dispatch", item.ticket, _shipped(item.term))
            await self._reply(w, ref, timeout=self.ack_timeout)
        except BaseException as exc:
            # The caller would never get the handle: make sure the body does not run on.
            self._fire(w, "cancel", item.ticket)
            if isinstance(exc, _actor_errors()):
                await self._await_end(w, self.grace)
                raise self._gone_error(w) from exc
            self._book.ask(run, "cancelled")
            if ref is not None and isinstance(exc, (asyncio.CancelledError, asyncio.TimeoutError)):
                # Cut with its call in flight: the body may have started, deaf to the
                # cancel. The run and its carrier end when the actor says so.
                self._spawn(self._settle(w, run, item, ref))
            else:
                self._book.end(run, error=exc if isinstance(exc, Exception) else None)
                self._done_on(w, rid)
            raise
        # A verb asked while the body was on its way.
        record = self._book.find(run)
        if record is not None and record.state != "ended":
            if record.signal.is_set():
                self._fire(w, "interrupt", item.ticket)
            if record.asked in ("cancelled", "stopped", "killed"):
                self._fire(w, "cancel", item.ticket)
        self._spawn(self._join(w, run, item))

    async def _send_quietly(self, w: _Carrier, run: RunHandle, item: _Item) -> None:
        with contextlib.suppress(Exception):
            await self._send(w, run, item)

    async def _join(self, w: _Carrier, run: RunHandle, item: _Item) -> None:
        """Wait for a dispatched body's end on the actor and record it."""
        try:
            kind, error = await self._call(w, "join", item.ticket)  # type: ignore[misc]
        except asyncio.CancelledError:
            raise
        except _actor_errors():
            return  # the actor is gone: its end records the run's
        except Exception as exc:
            error = await self._call_error(w, exc)
            if error is None:
                return
            kind = "err"
        rid = run.id
        if kind == "cancelled":
            self._end_cancelled(run)
        elif kind == "err":
            w.errors.append((rid, error))  # type: ignore[arg-type]
            _log.warning("cluster run %s failed: %r", rid, error)
        self._book.end(run, error=error if kind == "err" else None)  # type: ignore[arg-type]
        self._done_on(w, rid)

    def _end_cancelled(self, run: RunHandle) -> None:
        """A run the actor ended cancelled: by a verb asked, or ``failed`` with ``Cancelled``, as on mp.

        A body that raised its own cancel (or ``KeyboardInterrupt``) with no
        verb asked is not a cancel: nobody cancelled it.
        """
        record = self._book.find(run)
        if record is None or record.asked is not None:
            self._book.end(run)
            return
        error = Cancelled(f"run {run.id} ended cancelled, nobody asked")
        self._book.end(run, error=error, failed=True)

    async def _settle(self, w: _Carrier, run: RunHandle, item: _Item, ref: object) -> None:
        """A run whose caller cut its call (``ref``, already cancelled): end it when the actor does.

        The body may hold the actor's loop in sync code, or unwind slowly:
        until it ends, the run stays live and its carrier busy, as on mp.
        Once the call is over the body is opened or never will be, and the
        actor's ``join`` waits out its end. A carrier that ends first records
        the run's end.
        """
        call = asyncio.ensure_future(_awaited(ref))
        try:
            await asyncio.wait({call, w.ended}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            call.cancel()
        if w.state == "ended":
            return
        await self._join(w, run, item)

    async def _stop_quietly(self, w: _Carrier) -> None:
        with contextlib.suppress(Exception):
            await self._astop_carrier(w, self.grace)

    # --- runs: dispatch and teleport -------------------------------------------------------

    async def _adispatch(self, term: object, carrier: CarrierHandle | None) -> RunHandle:
        """Start a run of ``term``; its run handle once the actor accepted it, or once it is queued.

        With ``carrier`` (a held carrier's handle) the run goes to that actor;
        while it is busy the run waits pending on it. With ``carrier=None``
        the pool places the run on an actor of its own, stopped once idle;
        at ``limit`` the run waits pending in the pool queue. An error the
        body raises is logged and kept on the run's status and its carrier's.
        A caller that does not get the handle (no ack within ``ack_timeout``,
        or cancelled) could never reach the body, so it is cancelled for them.
        """
        self._check_open()
        if carrier is not None:
            w = self._target(carrier)
            run = self.ids.run(w.handle)
            item = _Item(next(self._tickets), term)
            if self._busy(w):
                self._book.add(run, queue="carrier", data=item)
                return run
            self._book.add(run, data=item)
            self._take(w, run)
            await self._send(w, run, item)
            return run
        w = self._new_carrier(held=False)
        item = _Item(next(self._tickets), term)
        if not self._take_slot():
            run = self.ids.run(w.handle)
            self._book.add(run, queue="pool", data=item)
            self._spawn(self._place(w, run, item))
            return run
        w.slot = True
        await self._provision(w, None)
        run = self.ids.run(w.handle)  # with the actor's keys, now known
        self._book.add(run, data=item)
        self._take(w, run)
        try:
            await self._send(w, run, item)
        except BaseException:
            self._kill_now(w, "killed")
            raise
        return run

    async def _place(self, w: _Carrier, run: RunHandle, item: _Item) -> None:
        """A run in the pool queue: wait for a slot, place it on ``w``, start it."""
        try:
            await self._acquire(w)
        except BaseException as exc:
            self._book.revoke(run)
            self._kill_now(w, "stopped")
            if isinstance(exc, asyncio.CancelledError):
                raise
            return  # the pool closed (the close revoked the run), or its carrier ended
        record = self._book.find(run)
        if record is None or record.state != "pending":
            self._kill_now(w, "stopped")  # revoked while it waited: give the slot back
            return
        try:
            await self._provision(w, None)
        except (CarrierGone, PoolClosed) as exc:
            self._book.end(run, error=exc, cause=exc.cause)
            return
        if not self._take(w, run):
            self._pump(w)  # revoked while the actor came up: stop it
            return
        with contextlib.suppress(Exception):
            await self._send(w, run, item)

    async def _ateleport(self, term: object, carrier: CarrierHandle | None) -> object:
        """Run ``term`` on ``carrier`` (an actor of the pool's own when None) and return its value.

        On a busy held carrier it waits its turn; at ``limit`` (no carrier)
        it waits for a slot. Cancelling the await cancels the body on the
        actor (``ray.cancel``). A run ended by someone's ``cancel`` raises
        ``Cancelled``; a carrier gone meanwhile raises ``CarrierGone`` with
        its cause. An error the body raised is raised here as itself.
        """
        self._check_open()
        if carrier is not None:
            return await self._teleport_on(self._target(carrier), term)
        w = self._new_carrier(held=False)
        try:
            await self._acquire(w)
        except BaseException:
            self._kill_now(w, "stopped")
            raise
        await self._provision(w, None)
        try:
            return await self._teleport_on(w, term)
        finally:
            # Its own carrier, for this one run: stopped however the run ended, so its slot comes back.
            await self._stop_quietly(w)

    async def _teleport_on(self, w: _Carrier, term: object) -> object:
        run = self.ids.run(w.handle)
        rid = run.id
        if self._busy(w):
            item = _Item(next(self._tickets), term, asyncio.get_running_loop().create_future())
            self._book.add(run, queue="carrier", data=item)
            try:
                await item.turn  # type: ignore[misc]
            except asyncio.CancelledError:
                if not self._book.revoke(run) and w.busy == rid:
                    self._book.ask(run, "cancelled")
                    self._book.end(run)
                    self._done_on(w, rid)
                raise
        else:
            item = _Item(next(self._tickets), term)
            self._book.add(run, data=item)
            self._take(w, run)
        ref = None
        try:
            ref = self._remote(w, "execute", item.ticket, _shipped(term))
            kind, value = await self._reply(w, ref)  # type: ignore[misc]
        except asyncio.CancelledError:
            # The caller's cancel goes up now; the run and its carrier end when the actor says so.
            self._book.ask(run, "cancelled")
            if ref is not None:
                self._spawn(self._settle(w, run, item, ref))
            else:
                self._book.end(run)
                self._done_on(w, rid)
            raise
        except _actor_errors() as exc:
            await self._await_end(w, self.grace)
            raise self._gone_error(w) from exc
        except Exception as exc:
            error = await self._call_error(w, exc)
            if error is None:
                raise self._gone_error(w) from exc
            kind, value = "err", error
        if kind == "cancelled":
            self._end_cancelled(run)
        elif kind == "err":
            w.errors.append((rid, value))  # type: ignore[arg-type]
        self._book.end(run, error=value if kind == "err" else None)  # type: ignore[arg-type]
        self._done_on(w, rid)
        if kind == "ok":
            return value
        if kind == "err":
            raise value  # type: ignore[misc]
        if w.state != "running":
            await self._await_end(w, self.grace)
            raise self._gone_error(w)
        msg = f"a teleport on cluster carrier {w.id} was cancelled"
        raise Cancelled(msg, handle=w.handle, run=rid)

    # --- run verbs ------------------------------------------------------------------------

    def _record(self, run: RunHandle) -> RunRecord:
        record = self._book.find(run)
        if record is None:
            raise UnknownHandle(run.id)
        return record

    def _drop(self, run: RunHandle) -> bool:
        """Drop a pending run; a teleport waiting its turn raises ``Cancelled``."""
        record = self._book.find(run)
        if not self._book.revoke(run):
            return False
        item = record.data if record is not None else None
        if isinstance(item, _Item) and item.turn is not None and not item.turn.done():
            msg = f"a teleport queued on cluster carrier {run['carrier']} was revoked"
            item.turn.set_exception(Cancelled(msg, handle=carrier_of(run), run=run.id))
        return True

    async def _arevoke(self, run: RunHandle) -> bool:
        """Drop a pending run (in the pool queue or a held carrier's) so it never starts; False once started."""
        self._record(run)
        return self._drop(run)

    async def _ainterrupt(self, run: RunHandle) -> None:
        """Set a run's interrupt flag. Cooperative; never waits. A no-op on an ended run."""
        self._interrupt_now(run)

    def _interrupt_now(self, run: RunHandle) -> None:
        record = self._record(run)
        if self._book.ask(run, "interrupted") is None:
            return
        w = self._carriers.get(str(run["carrier"]))
        if w is not None and w.started and record.state != "pending":
            self._fire(w, "interrupt", record.data.ticket)

    async def _acancel(self, run: RunHandle) -> None:
        """Cancel a run's body at its next await on the actor; a pending run is revoked. Never waits.

        The run exits ``cancelled``; a ``Teleport`` whose run was cancelled
        raises ``Cancelled``. Never overtakes the run: Ray may start the
        cancel call before the run's own, and the actor keeps it until the
        run opens. A body holding the actor's loop in sync code is not
        reached: ``stop`` or ``kill`` is. A no-op on an ended run.
        """
        self._cancel_now(run)

    def _cancel_now(self, run: RunHandle) -> None:
        record = self._record(run)
        if self._drop(run):
            return
        if self._book.ask(run, "cancelled") is None:
            return
        w = self._carriers.get(str(run["carrier"]))
        if w is not None and w.started:
            self._fire(w, "cancel", record.data.ticket)

    # --- either -------------------------------------------------------------------------------

    async def _astop(self, target: Handle, grace: float | None) -> RunStatus | CarrierStatus:
        """End gracefully within ``grace`` (the pool's by default); the status after.

        A carrier: the actor's ``shutdown`` (its run cancelled and waited
        for, its ctx torn down) within 80% of ``grace``, then ``ray.kill``.
        A shutdown that did not finish in time makes the cause ``killed``.
        Its run ends ``stopped``, its queued runs ``revoked``. A run:
        interrupt, then cancel at 60% of ``grace``, wait the rest; one still
        going then escalates on its actor (held or placed): ``ray.kill``,
        the run ``stopped``, the actor lost with cause ``killed``. A pending
        run is revoked. Cancelled midway, a carrier is killed and a run
        cancelled before the cancellation goes on up. Past ``grace``, while
        Ray has not yet landed the kill, the status reads ``stopping`` (the
        run still live) until Ray confirms its actor gone: ``wait`` for it.
        """
        budget = self.grace if grace is None else grace
        if isinstance(target, RunHandle):
            return await self._astop_run(target, budget)
        w, record = self._find(target)
        if w is None:
            if record is None:
                raise UnknownHandle(target.id)
            return record
        return await self._astop_carrier(w, budget)

    async def _astop_carrier(self, w: _Carrier, grace: float) -> CarrierStatus:
        self._ray_gone()
        if w.state == "ended":
            return w.status(self._book)
        if w.state == "stopping":
            # Already ending (another stop, or a kill): wait for that end, and
            # force it once this stop's own grace is spent.
            await self._await_end(w, grace)
            if w.state != "ended":
                w.escalated = True
                self._end_actor(w)
                await self._await_end(w, _MIN_STOP)
            return w.status(self._book)
        if w.hint is None:
            w.hint = "stopped"
        w.state = "stopping"
        if w.busy is not None:
            self._book.ask(w.busy, "stopped")
        start = time.monotonic()
        try:
            # Not in order (a run or the teardown cut short at the deadline): forced.
            if w.started and not await self._call(
                w,
                "shutdown",
                time.time() + _SHUTDOWN * grace,
                timeout=_SHUTDOWN * grace + 0.05,
            ):
                w.escalated = True
        except asyncio.CancelledError:
            self._kill_now(w, "killed")
            raise
        except asyncio.TimeoutError:
            w.escalated = True
        except Exception:  # noqa: S110 - gone meanwhile; the watch has its cause
            pass
        self._kill_now(w, "stopped")
        await self._await_end(w, max(grace - (time.monotonic() - start), _MIN_STOP))
        return w.status(self._book)

    async def _astop_run(self, run: RunHandle, grace: float) -> RunStatus:
        self._record(run)
        end = time.monotonic() + grace
        if self._drop(run):
            return self._book.status(run)
        if self._book.ask(run, "stopped") is None:
            return self._book.status(run)
        await astop_run(
            self._book,
            run,
            grace,
            interrupt=functools.partial(self._interrupt_now, run),
            cancel=functools.partial(self._cancel_now, run),
        )
        w = self._carriers.get(str(run["carrier"]))
        if w is not None and self._book.status(run).alive:
            # Still going: stuck in sync code, or deaf to the cancel. Escalate on
            # its carrier, held or placed: a forced actor end, cause ``killed``.
            w.escalated = True
            self._kill_now(w, "stopped")
            await self._await_end(w, max(end - time.monotonic(), _MIN_STOP))
        return self._book.status(run)

    async def _akill(self, target: Handle) -> None:
        """``ray.kill`` a carrier (a run's carrier) now and wait for its end. A pending run is revoked.

        The wait is the pool's ``grace`` at most: a kill Ray has not landed by
        then leaves the carrier ``stopping`` (its run live) until Ray confirms
        its actor gone, so ``wait`` for it. No teardown runs. The carrier's run
        ends ``killed``, the runs queued on it ``revoked``. Idempotent, and a
        no-op on a carrier gone or a run ended (its held carrier may run another
        by now). A handle another pool issued goes to ``reap``.
        """
        if isinstance(target, RunHandle):
            self._record(target)
            if self._drop(target) or self._book.ask(target, "killed") is None:
                return
        self._ray_gone()
        w = self._carriers.get(str(target["carrier"]))
        if w is None or w.state == "ended":
            return
        if w.busy is not None:
            self._book.ask(w.busy, "killed")
        w.hint = "killed"
        self._kill_now(w, "killed")
        await self._await_end(w, max(self.grace, _MIN_STOP))

    def _status(self, target: Handle) -> RunStatus | CarrierStatus:
        """What the pool knows of a run or a carrier, alive or ended. Never blocks, never calls an actor."""
        if isinstance(target, RunHandle):
            return self._book.status(target)
        w, record = self._find(target)
        if w is not None:
            return w.status(self._book)
        if record is not None:
            return record
        raise UnknownHandle(target.id)

    async def _await_exit(self, target: Handle, timeout: float | None) -> RunStatus | CarrierStatus:
        """Wait until a run or a carrier has ended, at most ``timeout``; its status then."""
        if isinstance(target, RunHandle):
            return await self._book.await_(target, timeout)
        w, record = self._find(target)
        if w is None:
            if record is None:
                raise UnknownHandle(target.id)
            return record
        await asyncio.wait({w.ended}, timeout=timeout)
        return self._status(target)

    # --- by handle, from any driver -------------------------------------------------------

    @classmethod
    def probe(cls, handle: Handle) -> RunStatus | CarrierStatus:
        """What Ray says about a cluster handle now, from any driver.

        Alive when an actor of that name and id is up in its namespace. A
        run handle reads its carrier: an ended carrier means the run ended
        ``lost`` as far as anyone here can tell. Connects to the handle's
        address first when this process has no Ray connection.
        """
        carrier = carrier_of(handle)
        alive = _lookup_actor(carrier) is not None
        if isinstance(handle, RunHandle):
            return RunStatus(
                handle=handle.copy(),
                state="running" if alive else "ended",
                exit=None if alive else "lost",
            )
        return CarrierStatus(handle=carrier, state="running" if alive else "ended")

    @classmethod
    def reap(cls, handle: Handle) -> None:
        """``ray.kill`` a cluster handle's actor from any driver, when it is still that actor."""
        actor = _lookup_actor(carrier_of(handle))
        if actor is not None:
            with contextlib.suppress(Exception):
                _ray().kill(actor, no_restart=True)  # type: ignore[attr-defined]


# How many times a fresh driver's connect tries to open a session the client server failed to start.
_SESSION_TRIES = 3
# The pause between two of those tries, in seconds.
_SESSION_PAUSE = 1.0


def _session_failed(exc: BaseException) -> bool:
    """The cluster's Ray Client server could not start a session for this client.

    Ray Client's proxy forks one server per new session, and the fork now and
    then dies in gRPC before it runs (seen about 1 in 8 on ray 2.55.1): the
    client gets this after about 40 s. A new session usually starts fine.
    """
    return isinstance(exc, ConnectionError) and "Initialization failure from server" in str(exc)


def _connect(carrier: CarrierHandle) -> None:
    """Connect this process to the handle's cluster when it has no Ray connection yet.

    A session the cluster's client server failed to start is tried again,
    ``_SESSION_TRIES`` times in all; any other failure is raised at once.
    """
    ray = _ray()
    if ray.is_initialized():  # type: ignore[attr-defined]
        return
    address = str(carrier.get("address") or "")
    if not address:
        msg = "no Ray connection here, and the handle names no address to connect to"
        raise RuntimeError(msg)
    for attempt in range(_SESSION_TRIES):
        try:
            ray.init(  # type: ignore[attr-defined]
                address=address,
                namespace=str(carrier.get("namespace") or "") or None,
                logging_level=logging.WARNING,
                log_to_driver=False,
            )
        except Exception as exc:
            if not _session_failed(exc) or attempt == _SESSION_TRIES - 1:
                raise
            with contextlib.suppress(Exception):
                ray.shutdown()  # type: ignore[attr-defined]  # the half-made client context
            time.sleep(_SESSION_PAUSE)
            continue
        return


def _actor_id_of(actor: object) -> str:
    with contextlib.suppress(Exception):
        return actor._actor_id.hex()  # type: ignore[attr-defined]
    return ""


def _lookup_actor(carrier: CarrierHandle) -> object | None:
    """The live actor a carrier handle names, or None when it is gone (or another actor took its name)."""
    ray = _ray()
    _connect(carrier)
    try:
        actor = ray.get_actor(str(carrier["name"]), namespace=str(carrier["namespace"]))  # type: ignore[attr-defined]
    except ValueError:
        return None
    expected = str(carrier.get("actor_id") or "")
    found = _actor_id_of(actor)
    if expected and found and expected != found:
        return None
    return actor
