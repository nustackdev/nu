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
  a carrier handle; the handle's shape says which.

Plus two classmethods that need no instance: ``probe`` (what the OS or Ray
says about a handle now) and ``reap`` (a forced end from any process, cap
``reap``).

Every method exists on the base: a verb whose cap the class lacks raises
``Unsupported(kind, verb)``, so it can never fall through to a half-built
path; a required verb the class has not built yet raises
``NotImplementedError``. A subclass declares what it has in
``capabilities`` and overrides those methods.

Capabilities, with the pools nustd ships as examples:

==========  =====================================================  ==  =======  =======  =====
cap         means                                                  mp  cluster  threads  tasks
==========  =====================================================  ==  =======  =======  =====
revoke      a pending run can be dropped                           y   y        y        y
interrupt   a running run's cooperative flag can be set            y   y        y        y
cancel      an error can be raised into a running body             y   y        -        y
stop        graceful end within a grace                            y   y        -        y
kill        forced end from outside the carrier                    y   y        -        -
reap        a carrier checked and killed by handle from elsewhere  y   y        -        -
isolate     a run's crash cannot take the caller                   y   y        -        -
sync        works under the sync runner                            y   -        y        -
==========  =====================================================  ==  =======  =======  =====

``launch``, ``carriers``, ``dispatch``, ``teleport``, ``status`` and
``wait`` are required of every pool: every pool has carriers.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from nu.context import Fabric

from .errors import Unsupported


if TYPE_CHECKING:
    from collections.abc import Mapping

    from nu.lang import Bracket

    from .handle import Handle, Ids
    from .records import CarrierStatus, RunStatus


__all__ = ["CAPS", "REQUIRED", "VERB_CAP", "PoolFabric", "has", "require"]


CAPS = frozenset({"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate", "sync"})
REQUIRED = frozenset({"launch", "carriers", "dispatch", "teleport", "status", "wait"})
# The cap each verb needs; a verb missing here is required of every pool.
VERB_CAP = {
    "revoke": "revoke",
    "interrupt": "interrupt",
    "cancel": "cancel",
    "stop": "stop",
    "kill": "kill",
    "reap": "reap",
}


def has(pool: PoolFabric | type[PoolFabric], verb: str) -> bool:
    """Whether ``pool`` (an instance or class) supports ``verb`` (or the cap of that name)."""
    cap = VERB_CAP.get(verb, verb)
    if cap in REQUIRED:
        return True
    return cap in pool.capabilities


def require(pool: PoolFabric | type[PoolFabric], verb: str) -> None:
    """Raise ``Unsupported(kind, verb)`` unless ``pool`` supports ``verb``."""
    if not has(pool, verb):
        raise Unsupported(pool.kind, verb)


class PoolFabric(Fabric):
    """The base of every pool fabric. Subclasses set ``kind`` and ``capabilities``.

    Attributes:
        kind: the pool kind, e.g. ``"mp"`` or ``"tasks"``.
        capabilities: the caps from the table above this class has.
        ids: the instance's identity (``handle.new_ids()``); a subclass sets
            it in ``__init__``. Handles it issues carry ``ids.owner``.

    Notes:
        - ``status`` on a handle this instance did not issue (another owner)
          delegates to ``probe``; ``akill`` on one delegates to ``reap``.
          That is status and kill by an opaque handle.
        - Sync twins (``launch``, ``teleport``, ``dispatch``, ``revoke``,
          ``interrupt``, ``cancel``, ``stop``, ``kill``, ``wait``) exist when
          the class has cap ``sync``. ``status`` and ``carriers`` never wait
          and serve both runners.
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

    def _unsupported(self, verb: str) -> Exception:
        """``Unsupported`` for a verb whose cap is missing; ``NotImplementedError`` for a required one."""
        if verb in REQUIRED:
            return NotImplementedError(f"{type(self).__name__} does not implement {verb!r} yet")
        return Unsupported(self.kind, verb)

    def owns(self, handle: Mapping[str, object]) -> bool:
        """Whether this instance issued ``handle``."""
        ids = getattr(self, "ids", None)
        return ids is not None and handle.get("owner") == ids.owner

    # --- carriers ----------------------------------------------------------

    async def alaunch(self, ctx: Bracket | None = None) -> Handle:
        """Provision a carrier and hold it; its carrier handle. ``ctx`` overrides the pool's."""
        raise self._unsupported("launch")

    def carriers(self) -> list[Handle]:
        """The live carrier handles."""
        raise self._unsupported("carriers")

    # --- runs ----------------------------------------------------------------

    async def adispatch(self, term: object, carrier: object = None) -> Handle:
        """Start a run of ``term`` (on ``carrier`` when given); its run handle."""
        raise self._unsupported("dispatch")

    async def ateleport(self, term: object, carrier: object = None) -> object:
        """Start a run of ``term`` (on ``carrier`` when given) and wait for its value."""
        raise self._unsupported("teleport")

    async def arevoke(self, run: object) -> bool:
        """Drop a pending run so it never starts. False once started or ended."""
        raise self._unsupported("revoke")

    async def ainterrupt(self, run: object) -> None:
        """Set the run's interrupt flag."""
        raise self._unsupported("interrupt")

    async def acancel(self, run: object) -> None:
        """Raise into the run's body."""
        raise self._unsupported("cancel")

    # --- either --------------------------------------------------------------

    async def astop(self, target: object, grace: float | None = None) -> RunStatus | CarrierStatus:
        """End a run or a carrier gracefully within ``grace``; the status after."""
        raise self._unsupported("stop")

    async def akill(self, target: object) -> None:
        """End a run's carrier, or a carrier, by force, now."""
        raise self._unsupported("kill")

    def status(self, target: object) -> RunStatus | CarrierStatus:
        """The record, alive or ended. Never blocks, never contacts a carrier."""
        raise self._unsupported("status")

    async def await_exit(
        self, target: object, timeout: float | None = None
    ) -> RunStatus | CarrierStatus:
        """Wait until ended, at most ``timeout``; the status then. Never raises on timeout."""
        raise self._unsupported("wait")

    # --- sync twins (cap "sync") -----------------------------------------

    def _sync_unsupported(self, verb: str) -> Exception:
        return self._unsupported(verb if "sync" in self.capabilities else "sync")

    def launch(self, ctx: Bracket | None = None) -> Handle:
        """Sync ``alaunch``."""
        raise self._sync_unsupported("launch")

    def dispatch(self, term: object, carrier: object = None) -> Handle:
        """Sync ``adispatch``."""
        raise self._sync_unsupported("dispatch")

    def teleport(self, term: object, carrier: object = None) -> object:
        """Sync ``ateleport``."""
        raise self._sync_unsupported("teleport")

    def revoke(self, run: object) -> bool:
        """Sync ``arevoke``."""
        raise self._sync_unsupported("revoke")

    def interrupt(self, run: object) -> None:
        """Sync ``ainterrupt``."""
        raise self._sync_unsupported("interrupt")

    def cancel(self, run: object) -> None:
        """Sync ``acancel``."""
        raise self._sync_unsupported("cancel")

    def stop(self, target: object, grace: float | None = None) -> RunStatus | CarrierStatus:
        """Sync ``astop``."""
        raise self._sync_unsupported("stop")

    def kill(self, target: object) -> None:
        """Sync ``akill``."""
        raise self._sync_unsupported("kill")

    def wait(self, target: object, timeout: float | None = None) -> RunStatus | CarrierStatus:
        """Sync ``await_exit``."""
        raise self._sync_unsupported("wait")

    # --- by handle, no instance ------------------------------------------

    @classmethod
    def probe(cls, handle: Mapping[str, object]) -> RunStatus | CarrierStatus:
        """What the OS (or Ray) says about ``handle`` now, from any process."""
        raise Unsupported(cls.kind, "probe")

    @classmethod
    def reap(cls, handle: Mapping[str, object]) -> None:
        """End ``handle``'s carrier by force from any process (cap ``reap``)."""
        raise Unsupported(cls.kind, "reap")
