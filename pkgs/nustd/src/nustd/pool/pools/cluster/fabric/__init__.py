"""``ActorPool``: the cluster pool, Ray actors as carriers.

The mirror of ``nustd.pool.pools.mp.ProcessPool`` on Ray. One ``Provide`` (the
``pool`` preset) owns the actors it provisions; the pool interactions address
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
cancel; ``kill`` is the answer there.

Async only (``async_only``): every Ray call is awaited on the loop.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import itertools
import logging
import time
from typing import TYPE_CHECKING, ClassVar

from nustd.pool.fabric import PoolFabric
from nustd.pool.fabric.book import RunBook
from nustd.pool.fabric.errors import (
    Cancelled,
    CarrierGone,
    PoolClosed,
    UnknownHandle,
    Unsupported,
)
from nustd.pool.fabric.handle import carrier_of, id_of, is_handle, is_run, kind_of, new_ids
from nustd.pool.fabric.records import LOST_CAUSES, CarrierStatus, RunStatus

from ._actor import actor_class


if TYPE_CHECKING:
    from collections.abc import Coroutine, Mapping

    from nu.lang import Bracket
    from nu.lang.runtime import Context
    from nustd.pool.fabric.handle import Handle


__all__ = ["ActorPool"]


_log = logging.getLogger("nustd.pool.pools.cluster")

# Ended carriers whose status stays readable.
_KEPT_ENDED = 1024
# The share of a run's ``stop`` grace spent waiting on its interrupt, before the cancel.
_POLITE = 0.6
# The least time a pool-placed carrier's stop gets after its run's stop used the grace.
_MIN_STOP = 0.5
# The share of a carrier's ``stop`` grace the actor's ``shutdown`` call may take.
_SHUTDOWN = 0.8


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


async def _awaited(ref: object) -> object:
    return await ref  # type: ignore[misc]


async def _aget(ref: object, timeout: float | None = None) -> object:
    """Await a Ray ref; a cancel or a timeout of the await cancels the remote call too.

    This is the cancel fix: without the ``ray.cancel`` an actor coroutine
    whose caller went away runs on to its end.
    """
    try:
        if timeout is None:
            return await ref  # type: ignore[misc]
        return await asyncio.wait_for(_awaited(ref), timeout)
    except (asyncio.CancelledError, asyncio.TimeoutError):
        _cancel_ref(ref)
        raise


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


def _ray_address(ctx: Context) -> str:
    """The address a fresh driver connects to for this pool's actors ("" when unknown).

    Under Ray Client it is the client address the bound ``RayCluster`` used;
    otherwise the cluster's GCS address.
    """
    ray = _ray()
    from .resources import RayCluster

    client = False
    with contextlib.suppress(Exception):
        client = bool(ray.util.client.ray.is_connected())  # type: ignore[attr-defined]
    if client:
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


class _Carrier:
    """The driver's books on one actor."""

    __slots__ = (
        "actor",
        "busy",
        "cause",
        "ended",
        "ended_at",
        "errors",
        "escalated",
        "handle",
        "held",
        "hint",
        "slot",
        "started",
        "started_at",
        "state",
    )

    def __init__(self, handle: dict[str, object], *, held: bool) -> None:
        self.handle = handle
        self.held = held
        self.actor: object = None
        self.state = "pending"
        self.hint: str | None = None
        self.escalated = False
        self.started = False
        self.slot = False
        self.started_at: float | None = None
        self.ended_at: float | None = None
        self.cause: str | None = None
        # The id of the run on it now, None when idle.
        self.busy: str | None = None
        self.errors: collections.deque[tuple[str, BaseException]] = collections.deque(maxlen=16)
        self.ended: asyncio.Future = asyncio.get_running_loop().create_future()

    @property
    def id(self) -> str:
        return str(self.handle["carrier"])

    def status(self, book: RunBook) -> CarrierStatus:
        run, queued = book.carrier_view(self.handle)
        return CarrierStatus(
            handle=dict(self.handle),  # type: ignore[arg-type]
            state=self.state,
            cause=self.cause,
            run=run,  # type: ignore[arg-type]
            queued=queued,  # type: ignore[arg-type]
            errors=tuple(self.errors),
            started_at=self.started_at,
            ended_at=self.ended_at,
        )


class ActorPool(PoolFabric):
    """Ray actors owned by one bracket: the cluster pool, every cap but ``sync``.

    Provided once around the tree that uses it, usually through the
    ``cluster.pool(...)`` preset, inside a Ray connection (``RayCluster``,
    or a ``ray.init`` already made). The interactions in
    ``nustd.pool.pools.cluster`` then address carriers (actors) and runs by
    handle: ``Launch`` holds a carrier and yields its handle, ``Dispatch``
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
      A body holding the actor's loop in sync code is not reached.
    - ``stop``: a run: interrupt, cancel at 60% of ``grace``; a run on an
      actor of the pool's own then has that actor's stop. A carrier: the
      actor's ``shutdown`` (its run cancelled, its ctx torn down) within 80%
      of ``grace``, then ``ray.kill``; its run ends ``stopped``, its queued
      runs ``revoked``.
    - ``kill``: ``ray.kill(no_restart=True)`` on the carrier (a run's
      carrier); its run ends ``killed``, its queued runs ``revoked``.
    - ``cancel``, ``stop`` and ``kill`` on a pending run revoke it.
    - ``status`` / ``kill`` on a handle another pool issued go to ``probe``
      / ``reap``, which look the actor up by name and id.

    Args:
        ctx: the bracket every actor keeps open for its life. Shipped to the
            actor, entered there, torn down when it stops; each actor holds
            its own. ``Launch`` can override it per carrier.
        limit: the most actors up at once (held ones included); None for no
            limit. Runs the pool places itself wait in the pool queue over
            it, and so does a ``Launch``.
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
        self.ids = new_ids()
        self._book = RunBook()
        self._carriers: dict[str, _Carrier] = {}
        self._gone: collections.OrderedDict[str, CarrierStatus] = collections.OrderedDict()
        self._tickets = itertools.count()
        self._used = 0
        self._slot_waiters: collections.deque[asyncio.Future] = collections.deque()
        self._bg: set[asyncio.Task] = set()
        self._closed = False
        self._address = ""
        self._ns = ""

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
        live = list(self._carriers.values())
        try:
            await asyncio.gather(
                *(self._astop_carrier(w, self.grace) for w in live), return_exceptions=True
            )
        except BaseException:
            for w in live:
                self._kill_now(w, "killed")
            raise
        finally:
            for w in list(self._carriers.values()):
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

    def _fire(self, ref: object) -> None:
        """Await a call nobody waits on, so its error is not left unhandled."""

        async def quietly() -> None:
            with contextlib.suppress(Exception):
                await _aget(ref)

        self._spawn(quietly())

    def _check_open(self) -> None:
        if self._closed:
            msg = f"the cluster pool {self.name!r} is closed"
            raise PoolClosed(msg, cause="stopped")

    def _foreign(self, target: object) -> bool:
        return is_handle(target) and not self.owns(target)  # type: ignore[arg-type]

    def _cid_of(self, target: object) -> str:
        """The carrier id a handle of this pool names (a run's carrier for a run handle)."""
        if is_handle(target):
            if kind_of(target) != self.kind:  # type: ignore[arg-type]
                msg = f"a {target['kind']} handle given to a cluster pool"  # type: ignore[index]
                raise TypeError(msg)
            if not self.owns(target) or "carrier" not in target:  # type: ignore[operator,arg-type]
                raise UnknownHandle(id_of(target))  # type: ignore[arg-type]
            return str(target["carrier"])  # type: ignore[index]
        msg = f"not a cluster carrier or run handle: {target!r}"
        raise TypeError(msg)

    def _find(self, target: object) -> tuple[_Carrier | None, CarrierStatus | None]:
        cid = self._cid_of(target)
        return self._carriers.get(cid), self._gone.get(cid)

    def _gone_error(self, w: _Carrier, what: str = "is gone") -> CarrierGone:
        cause = w.cause or w.hint or "crashed"
        return CarrierGone(f"cluster carrier {w.id} {what} ({cause})", handle=w.handle, cause=cause)

    def _target(self, target: object) -> _Carrier:
        """A live carrier to send a run to."""
        w, record = self._find(target)
        if w is None:
            if record is None:
                raise UnknownHandle(id_of(target))  # type: ignore[arg-type]
            raise CarrierGone(
                f"cluster carrier {record.id} is gone ({record.cause})",
                handle=record.handle,
                cause=record.cause,
            )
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
        w = _Carrier(handle, held=held)
        self._carriers[w.id] = w
        return w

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
        w.state = "ended"
        w.ended_at = time.time()
        w.cause = _cause(w.hint, started=w.started, escalated=w.escalated)
        self._carriers.pop(w.id, None)
        error = self._gone_error(w) if w.cause in LOST_CAUSES else None
        ended = self._book.end_carrier(w.handle, cause=w.cause, error=error)
        self._fail_turns(ended, self._gone_error(w))
        w.busy = None
        self._gone[w.id] = w.status(self._book)
        while len(self._gone) > _KEPT_ENDED:
            self._gone.popitem(last=False)
        if w.slot:
            w.slot = False
            self._release()
        if not w.ended.done():
            w.ended.set_result(None)

    async def _watch(self, w: _Carrier) -> None:
        """Wait on the actor's ``watch`` call; its failure is the actor's end."""
        ref = w.actor.watch.remote()  # type: ignore[attr-defined]
        try:
            await ref
        except asyncio.CancelledError:
            _cancel_ref(ref)
            raise
        except BaseException:  # noqa: S110 - any failure means the actor is gone
            pass
        self._carrier_ended(w)

    async def _await_end(self, w: _Carrier, timeout: float) -> None:
        """Wait for the watch to see ``w`` gone; past ``timeout`` record it ended anyway (it was killed)."""
        if not w.ended.done() and w.actor is not None:
            await asyncio.wait({w.ended}, timeout=max(timeout, 0.0))
        self._carrier_ended(w)

    def _kill_now(self, w: _Carrier, hint: str) -> None:
        """``ray.kill`` the actor now; the watch records the end."""
        if w.state == "ended":
            return
        if w.hint in (None, "stopped"):
            w.hint = hint
        w.state = "stopping"
        if w.actor is None:
            self._carrier_ended(w)
            return
        with contextlib.suppress(Exception):
            _ray().kill(w.actor, no_restart=True)  # type: ignore[attr-defined]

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
        return options

    # --- carriers: launch ------------------------------------------------------------

    async def alaunch(self, ctx: Bracket | None = None) -> Handle:
        """Provision an actor, hold it, wait until it built its Context from ``ctx``; its handle.

        ``ctx`` overrides the pool's. At ``limit`` it waits for a slot. An
        actor that is not placed and ready within ``ready_timeout``, or whose
        ``ctx`` raised, is killed and raises ``CarrierGone`` with cause
        ``init_failed``. Cancelled midway, the actor is killed before the
        cancellation goes on up.
        """
        self._check_open()
        w = self._new_carrier(held=True)
        try:
            await self._acquire(w)
        except BaseException:
            self._kill_now(w, "stopped")
            raise
        await self._provision(w, ctx)
        return dict(w.handle)  # type: ignore[return-value]

    async def _provision(self, w: _Carrier, ctx: Bracket | None) -> None:
        """Create ``w``'s actor and wait until it is ready; ``CarrierGone`` (``init_failed``) if not."""
        handle = w.handle
        w.actor = actor_class().options(**self._options(str(handle["name"]))).remote()  # type: ignore[attr-defined]
        self._spawn(self._watch(w))
        bracket = self.ctx if ctx is None else ctx
        try:
            kind, info = await _aget(w.actor.start.remote(bracket), timeout=self.ready_timeout)  # type: ignore[attr-defined,misc]
        except BaseException as exc:
            self._kill_now(w, "init_failed")
            if isinstance(exc, asyncio.CancelledError):
                raise
            await self._await_end(w, self.grace)
            if isinstance(exc, asyncio.TimeoutError):
                msg = f"cluster carrier {w.id} was not ready within {self.ready_timeout}s"
                raise CarrierGone(msg, handle=handle, cause="init_failed") from exc
            raise CarrierGone(
                f"cluster carrier {w.id} did not start: {exc}", handle=handle, cause="init_failed"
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

    def carriers(self) -> list[Handle]:
        """The live carrier handles, held or the pool's own, in launch order."""
        return [
            dict(w.handle)  # type: ignore[misc]
            for w in self._carriers.values()
            if w.started and w.state != "ended"
        ]

    # --- runs: one at a time on a carrier ------------------------------------------------

    def _busy(self, w: _Carrier) -> bool:
        return w.busy is not None or bool(self._book.queued(w.handle, queue="carrier"))

    def _take(self, w: _Carrier, run: Mapping[str, object]) -> bool:
        """Make ``run`` the one on ``w``; False when it is no longer live (revoked)."""
        if not self._book.start(run):
            return False
        w.busy = str(run["run"])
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

    async def _send(self, w: _Carrier, run: dict[str, object], item: _Item) -> None:
        """Ship a started run's body to ``w`` and wait for the ack; then join it in the background."""
        rid = str(run["run"])
        try:
            await _aget(w.actor.dispatch.remote(item.ticket, item.term), timeout=self.ack_timeout)  # type: ignore[attr-defined]
        except BaseException as exc:
            # The caller would never get the handle: make sure the body does not run on.
            self._fire(w.actor.cancel.remote(item.ticket))  # type: ignore[attr-defined]
            if isinstance(exc, _actor_errors()):
                await self._await_end(w, self.grace)
                raise self._gone_error(w) from exc
            self._book.ask(run, "cancelled")
            self._book.end(run, error=exc if isinstance(exc, Exception) else None)
            self._done_on(w, rid)
            raise
        # A verb asked while the body was on its way.
        record = self._book.find(run)
        if record is not None and record.state != "ended":
            if record.signal.is_set():
                self._fire(w.actor.interrupt.remote(item.ticket))  # type: ignore[attr-defined]
            if record.asked in ("cancelled", "stopped", "killed"):
                self._fire(w.actor.cancel.remote(item.ticket))  # type: ignore[attr-defined]
        self._spawn(self._join(w, run, item))

    async def _send_quietly(self, w: _Carrier, run: dict[str, object], item: _Item) -> None:
        with contextlib.suppress(Exception):
            await self._send(w, run, item)

    async def _join(self, w: _Carrier, run: dict[str, object], item: _Item) -> None:
        """Wait for a dispatched body's end on the actor and record it."""
        try:
            kind, error = await _aget(w.actor.join.remote(item.ticket))  # type: ignore[attr-defined,misc]
        except asyncio.CancelledError:
            raise
        except Exception:
            return  # the actor is gone: its end records the run's
        rid = str(run["run"])
        if kind == "cancelled":
            # Cancelled on the actor: by a verb asked here, or by its own close.
            self._book.ask(run, "cancelled")
        if kind == "err":
            w.errors.append((rid, error))  # type: ignore[arg-type]
            _log.warning("cluster run %s failed: %r", rid, error)
        self._book.end(run, error=error if kind == "err" else None)  # type: ignore[arg-type]
        self._done_on(w, rid)

    async def _stop_quietly(self, w: _Carrier) -> None:
        with contextlib.suppress(Exception):
            await self._astop_carrier(w, self.grace)

    # --- runs: dispatch and teleport -------------------------------------------------------

    async def adispatch(self, term: object, carrier: object = None) -> Handle:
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
                return run  # type: ignore[return-value]
            self._book.add(run, data=item)
            self._take(w, run)
            await self._send(w, run, item)
            return run  # type: ignore[return-value]
        w = self._new_carrier(held=False)
        item = _Item(next(self._tickets), term)
        if not self._take_slot():
            run = self.ids.run(w.handle)
            self._book.add(run, queue="pool", data=item)
            self._spawn(self._place(w, run, item))
            return run  # type: ignore[return-value]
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
        return run  # type: ignore[return-value]

    async def _place(self, w: _Carrier, run: dict[str, object], item: _Item) -> None:
        """A run in the pool queue: wait for a slot, place it on ``w``, start it."""
        try:
            await self._acquire(w)
        except BaseException as exc:
            self._book.revoke(run)
            self._kill_now(w, "stopped")
            if isinstance(exc, asyncio.CancelledError):
                raise
            return  # the pool closed: the close revoked the run
        record = self._book.find(run)
        if record is None or record.state != "pending":
            self._kill_now(w, "stopped")  # revoked while it waited: give the slot back
            return
        try:
            await self._provision(w, None)
        except CarrierGone as exc:
            self._book.end(run, error=exc, cause=exc.cause)
            return
        if not self._take(w, run):
            self._pump(w)  # revoked while the actor came up: stop it
            return
        with contextlib.suppress(Exception):
            await self._send(w, run, item)

    async def ateleport(self, term: object, carrier: object = None) -> object:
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
            if not self._busy(w):
                await self._stop_quietly(w)

    async def _teleport_on(self, w: _Carrier, term: object) -> object:
        run = self.ids.run(w.handle)
        rid = str(run["run"])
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
        try:
            kind, value = await _aget(w.actor.execute.remote(item.ticket, term))  # type: ignore[attr-defined,misc]
        except asyncio.CancelledError:
            self._book.ask(run, "cancelled")
            self._book.end(run)
            self._done_on(w, rid)
            raise
        except _actor_errors() as exc:
            await self._await_end(w, self.grace)
            raise self._gone_error(w) from exc
        if kind == "cancelled":
            self._book.ask(run, "cancelled")
        if kind == "err":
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

    def _record(self, run: object, verb: str) -> object:
        if not is_run(run):  # type: ignore[arg-type]
            raise Unsupported(self.kind, verb, f"{verb} takes a run handle, not a carrier handle")
        self._cid_of(run)
        record = self._book.find(run)  # type: ignore[arg-type]
        if record is None:
            raise UnknownHandle(run["run"])  # type: ignore[index]
        return record

    def _revoke(self, run: object) -> bool:
        """Drop a pending run; a teleport waiting its turn raises ``Cancelled``."""
        record = self._book.find(run)  # type: ignore[arg-type]
        if not self._book.revoke(run):  # type: ignore[arg-type]
            return False
        item = record.data if record is not None else None
        if isinstance(item, _Item) and item.turn is not None and not item.turn.done():
            msg = f"a teleport queued on cluster carrier {run['carrier']} was revoked"  # type: ignore[index]
            item.turn.set_exception(Cancelled(msg, handle=carrier_of(run), run=run["run"]))  # type: ignore[arg-type,index]
        return True

    async def arevoke(self, run: object) -> bool:
        """Drop a pending run (in the pool queue or a held carrier's) so it never starts; False once started."""
        self._record(run, "revoke")
        return self._revoke(run)

    async def ainterrupt(self, run: object) -> None:
        """Set a run's interrupt flag. Cooperative; never waits. A no-op on an ended run."""
        record = self._record(run, "interrupt")
        if self._book.ask(run, "interrupted") is None:  # type: ignore[arg-type]
            return
        w = self._carriers.get(str(run["carrier"]))  # type: ignore[index]
        if w is not None and w.started and record.state != "pending":  # type: ignore[attr-defined]
            self._fire(w.actor.interrupt.remote(record.data.ticket))  # type: ignore[attr-defined]

    async def acancel(self, run: object) -> None:
        """Cancel a run's body at its next await on the actor; a pending run is revoked. Never waits.

        The run exits ``cancelled``; a ``Teleport`` whose run was cancelled
        raises ``Cancelled``. A body holding the actor's loop in sync code
        is not reached: ``kill`` is. A no-op on an ended run.
        """
        record = self._record(run, "cancel")
        if self._revoke(run):
            return
        if self._book.ask(run, "cancelled") is None:  # type: ignore[arg-type]
            return
        w = self._carriers.get(str(run["carrier"]))  # type: ignore[index]
        if w is not None and w.started:
            self._fire(w.actor.cancel.remote(record.data.ticket))  # type: ignore[attr-defined]

    # --- either -------------------------------------------------------------------------------

    async def astop(self, target: object, grace: float | None = None) -> RunStatus | CarrierStatus:
        """End gracefully within ``grace`` (the pool's by default); the status after.

        A carrier: the actor's ``shutdown`` (its run cancelled and waited
        for, its ctx torn down) within 80% of ``grace``, then ``ray.kill``.
        A shutdown that did not finish in time makes the cause ``killed``.
        Its run ends ``stopped``, its queued runs ``revoked``. A run:
        interrupt, then cancel at 60% of ``grace``, wait the rest; a run on
        an actor of the pool's own then has that actor's stop. A pending run
        is revoked. Cancelled midway, a carrier is killed and a run
        cancelled before the cancellation goes on up.
        """
        budget = self.grace if grace is None else grace
        if is_run(target):  # type: ignore[arg-type]
            return await self._astop_run(target, budget)  # type: ignore[arg-type]
        w, record = self._find(target)
        if w is None:
            if record is None:
                raise UnknownHandle(id_of(target))  # type: ignore[arg-type]
            return record
        return await self._astop_carrier(w, budget)

    async def _astop_carrier(self, w: _Carrier, grace: float) -> CarrierStatus:
        if w.state == "ended":
            return self._gone.get(w.id) or w.status(self._book)
        if w.state == "stopping":
            # Already ending (another stop, or a kill): wait for that end.
            await self._await_end(w, grace)
            return self._gone.get(w.id) or w.status(self._book)
        if w.hint is None:
            w.hint = "stopped"
        w.state = "stopping"
        if w.busy is not None:
            self._book.ask(w.busy, "stopped")
        start = time.monotonic()
        try:
            if w.started:
                await _aget(
                    w.actor.shutdown.remote(time.time() + _SHUTDOWN * grace),  # type: ignore[attr-defined]
                    timeout=_SHUTDOWN * grace + 0.05,
                )
        except asyncio.CancelledError:
            self._kill_now(w, "killed")
            raise
        except asyncio.TimeoutError:
            w.escalated = True
        except Exception:  # noqa: S110 - gone meanwhile; the watch has its cause
            pass
        self._kill_now(w, "stopped")
        await self._await_end(w, max(grace - (time.monotonic() - start), _MIN_STOP))
        return self._gone.get(w.id) or w.status(self._book)

    async def _astop_run(self, run: dict[str, object], grace: float) -> RunStatus:
        self._record(run, "stop")
        end = time.monotonic() + grace
        if self._revoke(run):
            return self._book.status(run)
        if self._book.ask(run, "stopped") is None:
            return self._book.status(run)
        try:
            await self.ainterrupt(run)
            await self._book.await_(run, _POLITE * grace)
            if self._book.status(run).alive:
                await self.acancel(run)
                await self._book.await_(run, max(end - time.monotonic(), 0.0))
        except BaseException:
            await self.acancel(run)
            raise
        w = self._carriers.get(str(run["carrier"]))
        if w is not None and not w.held and self._book.status(run).alive:
            await self._astop_carrier(w, max(end - time.monotonic(), _MIN_STOP))
        return self._book.status(run)

    async def akill(self, target: object) -> None:
        """``ray.kill`` a carrier (a run's carrier) now and wait for its end. A pending run is revoked.

        No teardown runs. The carrier's run ends ``killed``, the runs queued
        on it ``revoked``. Idempotent, and a no-op on a carrier gone. A
        handle another pool issued goes to ``reap``.
        """
        if self._foreign(target):
            await asyncio.to_thread(type(self).reap, target)  # type: ignore[arg-type]
            return
        if is_run(target):  # type: ignore[arg-type]
            self._record(target, "kill")
            if self._revoke(target):
                return
        w = self._carriers.get(self._cid_of(target))
        if w is None or w.state == "ended":
            return
        if w.busy is not None:
            self._book.ask(w.busy, "killed")
        w.hint = "killed"
        self._kill_now(w, "killed")
        await self._await_end(w, self.grace)

    def status(self, target: object) -> RunStatus | CarrierStatus:
        """What the pool knows of a run or a carrier, alive or ended. Never blocks, never calls an actor.

        A handle another pool issued is answered by ``probe``.
        """
        if self._foreign(target):
            return type(self).probe(target)  # type: ignore[arg-type]
        if is_run(target):  # type: ignore[arg-type]
            self._cid_of(target)
            return self._book.status(target)  # type: ignore[arg-type]
        w, record = self._find(target)
        if w is not None:
            return w.status(self._book)
        if record is not None:
            return record
        raise UnknownHandle(id_of(target))  # type: ignore[arg-type]

    async def await_exit(
        self, target: object, timeout: float | None = None
    ) -> RunStatus | CarrierStatus:
        """Wait until a run or a carrier has ended, at most ``timeout``; its status then."""
        if is_run(target):  # type: ignore[arg-type]
            self._cid_of(target)
            return await self._book.await_(target, timeout)  # type: ignore[arg-type]
        w, record = self._find(target)
        if w is None:
            if record is None:
                raise UnknownHandle(id_of(target))  # type: ignore[arg-type]
            return record
        await asyncio.wait({w.ended}, timeout=timeout)
        return self.status(target)

    # --- by handle, from any driver -------------------------------------------------------

    @classmethod
    def probe(cls, handle: Mapping[str, object]) -> RunStatus | CarrierStatus:
        """What Ray says about a cluster handle now, from any driver.

        Alive when an actor of that name and id is up in its namespace. A
        run handle reads its carrier: an ended carrier means the run ended
        ``lost`` as far as anyone here can tell. Connects to the handle's
        address first when this process has no Ray connection.
        """
        carrier = carrier_of(handle)
        alive = _lookup_actor(carrier) is not None
        if is_run(handle):
            return RunStatus(
                handle=dict(handle),  # type: ignore[arg-type]
                state="running" if alive else "ended",
                exit=None if alive else "lost",
            )
        return CarrierStatus(
            handle=carrier,  # type: ignore[arg-type]
            state="running" if alive else "ended",
        )

    @classmethod
    def reap(cls, handle: Mapping[str, object]) -> None:
        """``ray.kill`` a cluster handle's actor from any driver, when it is still that actor."""
        actor = _lookup_actor(carrier_of(handle))
        if actor is not None:
            with contextlib.suppress(Exception):
                _ray().kill(actor, no_restart=True)  # type: ignore[attr-defined]


def _connect(carrier: Mapping[str, object]) -> None:
    """Connect this process to the handle's cluster when it has no Ray connection yet."""
    ray = _ray()
    if ray.is_initialized():  # type: ignore[attr-defined]
        return
    address = str(carrier.get("address") or "")
    if not address:
        msg = "no Ray connection here, and the handle names no address to connect to"
        raise RuntimeError(msg)
    ray.init(  # type: ignore[attr-defined]
        address=address,
        namespace=str(carrier.get("namespace") or "") or None,
        logging_level=logging.WARNING,
        log_to_driver=False,
    )


def _actor_id_of(actor: object) -> str:
    with contextlib.suppress(Exception):
        return actor._actor_id.hex()  # type: ignore[attr-defined]
    return ""


def _lookup_actor(carrier: Mapping[str, object]) -> object | None:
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
