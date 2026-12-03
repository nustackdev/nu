"""``ExecutorFabric``: the base fabric every executor subclasses, and its capability table.

An executor is a fabric that runs bodies somewhere and hands out handles for
them. Two families of methods:

- worker family (cap ``workers``): ``alaunch`` a worker, ``ateleport`` a
  body to it and wait for its value, list ``workers()``.
- task family: ``adispatch`` a body (fire and supervise), then ``arevoke``,
  ``ainterrupt``, ``acancel``, ``astop``, ``akill`` it, read ``status`` and
  ``await_exit``.

Plus two classmethods that need no instance: ``probe`` (what the OS or Ray
says about a handle now) and ``reap`` (a forced end from any process, cap
``reap``).

Every method exists on the base and raises ``Unsupported(kind, verb)``, so
a missing verb can never fall through to a half-built path. A subclass
declares what it has in ``capabilities`` and overrides those methods.

Capabilities, with the executors nustd ships as examples:

==========  ===================================================  ==  =======  =====  =======
cap         means                                                mp  cluster  tasks  threads
==========  ===================================================  ==  =======  =====  =======
revoke      Revoke                                               y   y        y      y
interrupt   Interrupt, and every task gets a TaskSignal          y   y        y      y
cancel      Cancel                                               y   y        y      -
stop        Stop                                                 y   y        y      -
kill        Kill                                                 y   y        -      -
workers     Launch, Workers, Teleport, ``worker=`` on Dispatch   y   y        -      -
reap        kill by handle from another process                  y   y        -      -
isolate     a body crash cannot reach the caller or siblings     y   y        -      -
sync        the sync runner works                                y   -        -      y
==========  ===================================================  ==  =======  =====  =======

``dispatch``, ``status`` and ``wait`` are required of every executor.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from nu.context import Fabric

from .errors import Unsupported


if TYPE_CHECKING:
    from collections.abc import Mapping

    from nu.lang import Bracket

    from .handle import Handle, Ids
    from .status import Status


__all__ = ["CAPS", "REQUIRED", "VERB_CAP", "ExecutorFabric", "has", "require"]


CAPS = frozenset(
    {"revoke", "interrupt", "cancel", "stop", "kill", "workers", "reap", "isolate", "sync"}
)
REQUIRED = frozenset({"dispatch", "status", "wait"})
# The cap each verb needs; a verb missing here is required of every executor.
VERB_CAP = {
    "launch": "workers",
    "workers": "workers",
    "teleport": "workers",
    "revoke": "revoke",
    "interrupt": "interrupt",
    "cancel": "cancel",
    "stop": "stop",
    "kill": "kill",
    "reap": "reap",
}


def has(executor: ExecutorFabric | type[ExecutorFabric], verb: str) -> bool:
    """Whether ``executor`` (an instance or class) supports ``verb`` (or the cap of that name)."""
    cap = VERB_CAP.get(verb, verb)
    if cap in REQUIRED:
        return True
    return cap in executor.capabilities


def require(executor: ExecutorFabric | type[ExecutorFabric], verb: str) -> None:
    """Raise ``Unsupported(kind, verb)`` unless ``executor`` supports ``verb``."""
    if not has(executor, verb):
        raise Unsupported(executor.kind, verb)


class ExecutorFabric(Fabric):
    """The base of every executor fabric. Subclasses set ``kind`` and ``capabilities``.

    Attributes:
        kind: the executor kind, e.g. ``"mp"`` or ``"tasks"``.
        capabilities: the caps from the table above this class has.
        ids: the instance's identity (``handle.new_ids()``); a subclass sets
            it in ``__init__``. Handles it issues carry ``ids.owner``.

    Notes:
        - ``status`` on a handle this instance did not issue (another owner)
          delegates to ``probe``; ``akill`` on one delegates to ``reap``.
          That is status and kill by an opaque handle.
        - Sync twins (``launch``, ``teleport``, ``dispatch``, ``revoke``,
          ``interrupt``, ``cancel``, ``stop``, ``kill``, ``wait``) exist when
          the class has cap ``sync``. ``status`` and ``workers`` never wait
          and serve both runners.
    """

    kind: ClassVar[str] = "executor"
    capabilities: ClassVar[frozenset[str]] = frozenset()
    ids: Ids

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        unknown = set(cls.capabilities) - CAPS
        if unknown:
            msg = f"{cls.__name__}.capabilities has unknown caps: {sorted(unknown)}"
            raise TypeError(msg)

    def _unsupported(self, verb: str) -> Unsupported:
        return Unsupported(self.kind, verb)

    def owns(self, handle: Mapping[str, object]) -> bool:
        """Whether this instance issued ``handle``."""
        ids = getattr(self, "ids", None)
        return ids is not None and handle.get("owner") == ids.owner

    # --- worker family (cap "workers") ---------------------------------

    async def alaunch(self, init: Bracket | None = None) -> Handle:
        """Hand out a worker ready to take requests; its handle."""
        raise self._unsupported("launch")

    async def ateleport(self, worker: object, term: object) -> object:
        """Run ``term`` on ``worker`` and wait for its value."""
        raise self._unsupported("teleport")

    def workers(self) -> list[Handle]:
        """The live worker handles handed out."""
        raise self._unsupported("workers")

    # --- task family -----------------------------------------------------

    async def adispatch(self, term: object, worker: object = None) -> Handle:
        """Run ``term`` as a task; its handle once the executor accepted it."""
        raise self._unsupported("dispatch")

    async def arevoke(self, task: object) -> bool:
        """Drop a pending task so it never starts. False once started or ended."""
        raise self._unsupported("revoke")

    async def ainterrupt(self, target: object) -> None:
        """Set the task's (or every task on the worker's) interrupt flag."""
        raise self._unsupported("interrupt")

    async def acancel(self, target: object) -> None:
        """Raise into the body (every body on a worker)."""
        raise self._unsupported("cancel")

    async def astop(self, target: object, grace: float | None = None) -> Status:
        """End gracefully within ``grace``; the status after."""
        raise self._unsupported("stop")

    async def akill(self, target: object) -> None:
        """End by force, now."""
        raise self._unsupported("kill")

    def status(self, target: object) -> Status:
        """The record, alive or ended. Never blocks, never contacts a worker."""
        raise self._unsupported("status")

    async def await_exit(self, target: object, timeout: float | None = None) -> Status:
        """Wait until ended, at most ``timeout``; the status then. Never raises on timeout."""
        raise self._unsupported("wait")

    # --- sync twins (cap "sync") -----------------------------------------

    def launch(self, init: Bracket | None = None) -> Handle:
        """Sync ``alaunch``."""
        raise self._unsupported("launch" if "sync" in self.capabilities else "sync")

    def teleport(self, worker: object, term: object) -> object:
        """Sync ``ateleport``."""
        raise self._unsupported("teleport" if "sync" in self.capabilities else "sync")

    def dispatch(self, term: object, worker: object = None) -> Handle:
        """Sync ``adispatch``."""
        raise self._unsupported("dispatch" if "sync" in self.capabilities else "sync")

    def revoke(self, task: object) -> bool:
        """Sync ``arevoke``."""
        raise self._unsupported("revoke" if "sync" in self.capabilities else "sync")

    def interrupt(self, target: object) -> None:
        """Sync ``ainterrupt``."""
        raise self._unsupported("interrupt" if "sync" in self.capabilities else "sync")

    def cancel(self, target: object) -> None:
        """Sync ``acancel``."""
        raise self._unsupported("cancel" if "sync" in self.capabilities else "sync")

    def stop(self, target: object, grace: float | None = None) -> Status:
        """Sync ``astop``."""
        raise self._unsupported("stop" if "sync" in self.capabilities else "sync")

    def kill(self, target: object) -> None:
        """Sync ``akill``."""
        raise self._unsupported("kill" if "sync" in self.capabilities else "sync")

    def wait(self, target: object, timeout: float | None = None) -> Status:
        """Sync ``await_exit``."""
        raise self._unsupported("wait" if "sync" in self.capabilities else "sync")

    # --- by handle, no instance ------------------------------------------

    @classmethod
    def probe(cls, handle: Mapping[str, object]) -> Status:
        """What the OS (or Ray) says about ``handle`` now, from any process."""
        raise Unsupported(cls.kind, "probe")

    @classmethod
    def reap(cls, handle: Mapping[str, object]) -> None:
        """End ``handle``'s worker by force from any process (cap ``reap``)."""
        raise Unsupported(cls.kind, "reap")
