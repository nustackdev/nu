"""``PoolFabric``: the base fabric every pool subclasses, and its capability table.

A pool is a fabric that accepts Nu bodies, provisions carriers for them and
answers for both by handle. Every pool has the same structure, pool ->
carrier -> run, and differs only in the capabilities it lacks.

Methods, by noun:

- carrier: ``alaunch(ctx)`` provisions a carrier and holds it (its handle),
  ``carriers()`` lists the live ones.
- run: ``adispatch(term, carrier)`` starts a run (its handle),
  ``ateleport(term, carrier)`` starts one and waits for its value,
  ``arevoke``, ``ainterrupt``, ``acancel`` act on a run.
- either: ``astop``, ``akill``, ``status`` and ``await_exit`` take a run or
  a carrier handle; the handle's type says which.

Plus two classmethods that need no instance: ``probe`` (what the OS or Ray
says about a handle now) and ``reap`` (a forced end from any process, cap
``reap``).

Every public verb lives on the base and does the checks all pools share
before it calls the pool's private one (``arevoke`` -> ``_arevoke``): a
verb whose cap the class lacks raises ``Unsupported(kind, verb)``, so it
can never fall through to a half-built path; a handle of the wrong type is
refused; a handle another pool issued is answered by ``probe`` or ``reap``
where the verb allows, else ``UnknownHandle``. A required verb the class has
not built yet raises ``NotImplementedError``. A subclass declares what it
has in ``capabilities`` and overrides the private verbs.

Capabilities, with the pools nustd ships as examples:

==========  =====================================================  ==  =======  =======  =====
cap         means                                                  mp  cluster  threads  tasks
==========  =====================================================  ==  =======  =======  =====
revoke      a pending run can be dropped                           y   y        y        y
interrupt   a running run's cooperative flag can be set            y   y        y        y
cancel      an error can be raised into a running body             y   y        -        y
stop        graceful end within a grace (threads: cooperative)     y   y        y        y
kill        forced end from outside the carrier                    y   y        -        -
reap        a carrier checked and killed by handle from elsewhere  y   y        -        -
isolate     a run's crash cannot take the caller                   y   y        -        -
sync        works under the sync runner                            y   -        y        -
==========  =====================================================  ==  =======  =======  =====

``launch``, ``carriers``, ``dispatch``, ``teleport``, ``status`` and
``wait`` are required of every pool: every pool has carriers.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, ClassVar

from nu.context import Fabric

from .book import QUEUES, RunBook, RunRecord
from .carriers import CarrierBook, CarrierRecord, probe_owner
from .errors import Cancelled, CarrierGone, PoolClosed, PoolError, UnknownHandle, Unsupported
from .handle import CarrierHandle, Handle, Ids, RunHandle, as_handle, carrier_of
from .records import (
    CAUSES,
    EXITS,
    LET_GO,
    LOST_CAUSES,
    STATES,
    VERB_EXITS,
    CarrierStatus,
    RunStatus,
    exit_of,
    let_go,
    stronger,
)
from .signal import Flag, RunSignal, bind_signal, signal_of
from .stop import POLITE, astop_run, stop_run


if TYPE_CHECKING:
    from nu.lang import Bracket


__all__ = [
    "CAPS",
    "CAUSES",
    "EXITS",
    "LET_GO",
    "LOST_CAUSES",
    "POLITE",
    "QUEUES",
    "REQUIRED",
    "STATES",
    "VERB_EXITS",
    "Cancelled",
    "CarrierBook",
    "CarrierGone",
    "CarrierHandle",
    "CarrierRecord",
    "CarrierStatus",
    "Flag",
    "Handle",
    "Ids",
    "PoolClosed",
    "PoolError",
    "PoolFabric",
    "RunBook",
    "RunHandle",
    "RunRecord",
    "RunSignal",
    "RunStatus",
    "UnknownHandle",
    "Unsupported",
    "as_handle",
    "astop_run",
    "bind_signal",
    "carrier_of",
    "exit_of",
    "has",
    "let_go",
    "probe_owner",
    "require",
    "signal_of",
    "stop_run",
    "stronger",
]


CAPS = frozenset({"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate", "sync"})
REQUIRED = frozenset({"launch", "carriers", "dispatch", "teleport", "status", "wait"})


def has(pool: PoolFabric | type[PoolFabric], verb: str) -> bool:
    """Whether ``pool`` (an instance or class) supports ``verb``: a required verb, or a cap it has.

    A verb with a cap is named like its cap (``cancel`` needs cap ``cancel``).
    """
    return verb in REQUIRED or verb in pool.capabilities


def require(pool: PoolFabric | type[PoolFabric], verb: str) -> None:
    """Raise ``Unsupported(kind, verb)`` unless ``pool`` supports ``verb``."""
    if not has(pool, verb):
        raise Unsupported(pool.kind, verb)


class PoolFabric(Fabric):
    """The base of every pool fabric. Subclasses set ``kind`` and ``capabilities``.

    The public verbs live here and do the checks every pool shares, in this
    order, before anything happens: the verb's cap (``Unsupported``), the
    handle's type (a run verb refuses a carrier handle, ``carrier=`` a run
    handle), then whose handle it is. A handle another pool issued is
    answered by ``probe`` (``status``, ``wait``) or ``reap`` (``kill``), and
    refused with ``UnknownHandle`` by every other verb. Then the public verb
    calls the pool's private one of the same name (``arevoke`` ->
    ``_arevoke``, ``stop`` -> ``_stop``), which a subclass overrides and which
    only ever sees a handle it issued.

    Attributes:
        kind: the pool kind, e.g. ``"mp"`` or ``"tasks"``.
        capabilities: the caps from the table above this class has.
        ids: the instance's identity (``Ids()``); a subclass sets it in
            ``__init__``. Handles it issues carry ``ids.owner``.

    Notes:
        - Sync twins (``launch``, ``teleport``, ``dispatch``, ``revoke``,
          ``interrupt``, ``cancel``, ``stop``, ``kill``, ``wait``) work when
          the class has cap ``sync``. ``status`` and ``carriers`` never wait
          and serve both runners.
        - A private verb a class has the cap for but did not build raises
          ``NotImplementedError``.
    """

    kind: ClassVar[str] = "pool"
    capabilities: ClassVar[frozenset[str]] = frozenset()
    ids: Ids

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        unknown = set(cls.capabilities) - CAPS
        if unknown:
            msg = f"{cls.__name__}.capabilities has unknown caps: {sorted(unknown)}"
            raise TypeError(msg)

    def owns(self, handle: Handle) -> bool:
        """Whether this instance issued ``handle``."""
        return handle.get("owner") == self.ids.owner

    # --- the shared checks -----------------------------------------------------

    def _sync(self, verb: str) -> None:
        """A sync twin: cap ``sync``, then the verb's own cap."""
        if "sync" not in self.capabilities:
            raise Unsupported(self.kind, "sync", f"{verb} under the sync runner")
        require(self, verb)

    def _mine(self, target: object, verb: str) -> Handle:
        """``target``, a handle this instance issued."""
        if not isinstance(target, Handle):
            msg = f"{verb}: not a pool handle: {target!r}"
            raise TypeError(msg)
        if not self.owns(target):
            msg = f"{verb}: {target.id} was not issued by this {self.kind} pool"
            raise UnknownHandle(msg)
        return target

    def _run_arg(self, target: object, verb: str) -> RunHandle:
        """``target``, a run handle this instance issued; a carrier handle is ``Unsupported``."""
        if isinstance(target, CarrierHandle):
            raise Unsupported(self.kind, verb, f"{verb} takes a run handle, not a carrier handle")
        if not isinstance(target, RunHandle):
            msg = f"{verb}: not a run handle: {target!r}"
            raise TypeError(msg)
        return self._mine(target, verb)  # type: ignore[return-value]

    def _carrier_arg(self, carrier: object, verb: str) -> CarrierHandle | None:
        """A ``carrier=`` argument: None, or a carrier handle this instance issued."""
        if carrier is None:
            return None
        if not isinstance(carrier, CarrierHandle):
            raise Unsupported(self.kind, verb, "carrier= takes a carrier handle, not a run handle")
        return self._mine(carrier, verb)  # type: ignore[return-value]

    # --- carriers ----------------------------------------------------------

    async def alaunch(self, ctx: Bracket | None = None) -> CarrierHandle:
        """Provision a carrier and hold it; its carrier handle. ``ctx`` overrides the pool's."""
        return await self._alaunch(ctx)

    def carriers(self) -> list[CarrierHandle]:
        """The live held carrier handles."""
        raise NotImplementedError(f"{type(self).__name__} does not list its carriers yet")

    # --- runs ----------------------------------------------------------------

    async def adispatch(self, term: object, carrier: CarrierHandle | None = None) -> RunHandle:
        """Start a run of ``term`` (on ``carrier`` when given); its run handle."""
        return await self._adispatch(term, self._carrier_arg(carrier, "dispatch"))

    async def ateleport(self, term: object, carrier: CarrierHandle | None = None) -> object:
        """Start a run of ``term`` (on ``carrier`` when given) and wait for its value."""
        return await self._ateleport(term, self._carrier_arg(carrier, "teleport"))

    async def arevoke(self, run: RunHandle) -> bool:
        """Drop a pending run so it never starts. False once started or ended."""
        require(self, "revoke")
        return await self._arevoke(self._run_arg(run, "revoke"))

    async def ainterrupt(self, run: RunHandle) -> None:
        """Set the run's interrupt flag."""
        require(self, "interrupt")
        await self._ainterrupt(self._run_arg(run, "interrupt"))

    async def acancel(self, run: RunHandle) -> None:
        """Raise a cancel into the run's body at its next await."""
        require(self, "cancel")
        await self._acancel(self._run_arg(run, "cancel"))

    # --- either --------------------------------------------------------------

    async def astop(self, target: Handle, grace: float | None = None) -> RunStatus | CarrierStatus:
        """End a run or a carrier gracefully within ``grace``; the status after."""
        require(self, "stop")
        return await self._astop(self._mine(target, "stop"), grace)

    async def akill(self, target: Handle) -> None:
        """End a run's carrier, or a carrier, by force, now. Another pool's handle goes to ``reap``."""
        require(self, "kill")
        if isinstance(target, Handle) and not self.owns(target):
            await asyncio.to_thread(type(self).reap, target)
            return
        await self._akill(self._mine(target, "kill"))

    def status(self, target: Handle) -> RunStatus | CarrierStatus:
        """The record, alive or ended. Never blocks. Another pool's handle reads ``probe``."""
        if isinstance(target, Handle) and not self.owns(target):
            return type(self).probe(target)
        return self._status(self._mine(target, "status"))

    async def await_exit(
        self, target: Handle, timeout: float | None = None
    ) -> RunStatus | CarrierStatus:
        """Wait until ended, at most ``timeout``; the status then. Never raises on timeout.

        Another pool's handle reads ``probe`` at once.
        """
        if isinstance(target, Handle) and not self.owns(target):
            return type(self).probe(target)
        return await self._await_exit(self._mine(target, "wait"), timeout)

    # --- sync twins (cap "sync") -----------------------------------------

    def launch(self, ctx: Bracket | None = None) -> CarrierHandle:
        """Sync ``alaunch``."""
        self._sync("launch")
        return self._launch(ctx)

    def dispatch(self, term: object, carrier: CarrierHandle | None = None) -> RunHandle:
        """Sync ``adispatch``."""
        self._sync("dispatch")
        return self._dispatch(term, self._carrier_arg(carrier, "dispatch"))

    def teleport(self, term: object, carrier: CarrierHandle | None = None) -> object:
        """Sync ``ateleport``."""
        self._sync("teleport")
        return self._teleport(term, self._carrier_arg(carrier, "teleport"))

    def revoke(self, run: RunHandle) -> bool:
        """Sync ``arevoke``."""
        self._sync("revoke")
        return self._revoke(self._run_arg(run, "revoke"))

    def interrupt(self, run: RunHandle) -> None:
        """Sync ``ainterrupt``."""
        self._sync("interrupt")
        self._interrupt(self._run_arg(run, "interrupt"))

    def cancel(self, run: RunHandle) -> None:
        """Sync ``acancel``."""
        self._sync("cancel")
        self._cancel(self._run_arg(run, "cancel"))

    def stop(self, target: Handle, grace: float | None = None) -> RunStatus | CarrierStatus:
        """Sync ``astop``."""
        self._sync("stop")
        return self._stop(self._mine(target, "stop"), grace)

    def kill(self, target: Handle) -> None:
        """Sync ``akill``."""
        self._sync("kill")
        if isinstance(target, Handle) and not self.owns(target):
            type(self).reap(target)
            return
        self._kill(self._mine(target, "kill"))

    def wait(self, target: Handle, timeout: float | None = None) -> RunStatus | CarrierStatus:
        """Sync ``await_exit``."""
        self._sync("wait")
        if isinstance(target, Handle) and not self.owns(target):
            return type(self).probe(target)
        return self._wait(self._mine(target, "wait"), timeout)

    # --- what a pool builds: its private verbs, past the checks ------------

    def _todo(self, verb: str) -> NotImplementedError:
        return NotImplementedError(f"{type(self).__name__} does not implement {verb!r} yet")

    async def _alaunch(self, ctx: Bracket | None) -> CarrierHandle:
        raise self._todo("launch")

    async def _adispatch(self, term: object, carrier: CarrierHandle | None) -> RunHandle:
        raise self._todo("dispatch")

    async def _ateleport(self, term: object, carrier: CarrierHandle | None) -> object:
        raise self._todo("teleport")

    async def _arevoke(self, run: RunHandle) -> bool:
        raise self._todo("revoke")

    async def _ainterrupt(self, run: RunHandle) -> None:
        raise self._todo("interrupt")

    async def _acancel(self, run: RunHandle) -> None:
        raise self._todo("cancel")

    async def _astop(self, target: Handle, grace: float | None) -> RunStatus | CarrierStatus:
        raise self._todo("stop")

    async def _akill(self, target: Handle) -> None:
        raise self._todo("kill")

    def _status(self, target: Handle) -> RunStatus | CarrierStatus:
        raise self._todo("status")

    async def _await_exit(self, target: Handle, timeout: float | None) -> RunStatus | CarrierStatus:
        raise self._todo("wait")

    def _launch(self, ctx: Bracket | None) -> CarrierHandle:
        raise self._todo("launch")

    def _dispatch(self, term: object, carrier: CarrierHandle | None) -> RunHandle:
        raise self._todo("dispatch")

    def _teleport(self, term: object, carrier: CarrierHandle | None) -> object:
        raise self._todo("teleport")

    def _revoke(self, run: RunHandle) -> bool:
        raise self._todo("revoke")

    def _interrupt(self, run: RunHandle) -> None:
        raise self._todo("interrupt")

    def _cancel(self, run: RunHandle) -> None:
        raise self._todo("cancel")

    def _stop(self, target: Handle, grace: float | None) -> RunStatus | CarrierStatus:
        raise self._todo("stop")

    def _kill(self, target: Handle) -> None:
        raise self._todo("kill")

    def _wait(self, target: Handle, timeout: float | None) -> RunStatus | CarrierStatus:
        raise self._todo("wait")

    # --- by handle, no instance ------------------------------------------

    @classmethod
    def probe(cls, handle: Handle) -> RunStatus | CarrierStatus:
        """What the OS (or Ray) says about ``handle`` now, from any process."""
        raise Unsupported(cls.kind, "probe")

    @classmethod
    def reap(cls, handle: Handle) -> None:
        """End ``handle``'s carrier by force from any process (cap ``reap``)."""
        raise Unsupported(cls.kind, "reap")
