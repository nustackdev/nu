"""``Facade``: the base every executor module's ``Executor`` subclasses.

A facade binds one value, the executor's tag, and gathers the ops as
methods, the way nulog's ``Logger`` binds a stream name. Each module's
``Executor`` is two class attributes::

    class Executor(Facade):
        ref = PoolRef
        fabric = WorkerPool

Every method lives once, here, so all four facades expose the same names.
A method whose verb the fabric lacks raises ``Unsupported`` when it is
called, before a term exists: ``threads.Executor().cancel(h)`` fails on that
line. ``Executor.capabilities`` and ``Executor.kind`` read the fabric's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from nu.lang.sentinels import UNSET

from . import ops
from .fabric import ExecutorFabric, require
from .refs import ExecutorRef


if TYPE_CHECKING:
    import nu
    from nu.lang import Bracket, Nu


__all__ = ["Facade"]


class Facade:
    """An executor, addressed by tag, with every op as a method.

    Args:
        tag: the tag the executor was bound under (its preset's ``tags``),
            or a term yielding it. Omit it for the untagged one.

    Attributes:
        ref: the module's ref class (``PoolRef``).
        fabric: the module's fabric class (``WorkerPool``).
        kind: the fabric's kind.
        capabilities: the fabric's capabilities.
    """

    ref: ClassVar[type[ExecutorRef]] = ExecutorRef
    fabric: ClassVar[type[ExecutorFabric]] = ExecutorFabric
    kind: ClassVar[str] = ExecutorFabric.kind
    capabilities: ClassVar[frozenset[str]] = frozenset()

    __slots__ = ("_ref",)

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        cls.kind = cls.fabric.kind
        cls.capabilities = cls.fabric.capabilities

    def __init__(self, tag: object = UNSET) -> None:
        # A ref of this facade's own class is taken as is (the ref's fluent
        # methods hand themselves over); anything else is a tag.
        self._ref = tag if isinstance(tag, self.ref) else self.ref(tag)

    def __repr__(self) -> str:
        return f"{type(self).__module__}.{type(self).__name__}({self._ref!r})"

    @property
    def at(self) -> ExecutorRef:
        """The ref this facade addresses: slot 0 of every term it builds."""
        return self._ref

    def _gate(self, verb: str) -> None:
        require(self.fabric, verb)

    # --- worker family -------------------------------------------------

    def launch(self, init: Bracket | Nu | None = None) -> nu.Dict:
        """Hand out a worker; yields its handle."""
        self._gate("launch")
        return ops.launch(self._ref, init)

    def workers(self) -> nu.Iterator:
        """Every live worker handle."""
        self._gate("workers")
        return ops.workers(self._ref)

    def teleport(self, body: object, worker: object = None, /, **args: object) -> Nu:
        """Run ``body`` on ``worker`` and yield its value."""
        self._gate("teleport")
        return ops.teleport(self._ref, body, worker, **args)

    # --- task family ----------------------------------------------------

    def dispatch(self, body: object, worker: object = None, /, **args: object) -> nu.Dict:
        """Run ``body`` as a task; yields its task handle."""
        if worker is not None:
            self._gate("workers")
        return ops.dispatch(self._ref, body, worker, **args)

    def revoke(self, task: object) -> nu.Bool:
        """Drop a pending task; yields whether it was."""
        self._gate("revoke")
        return ops.revoke(self._ref, task)

    def interrupt(self, target: object) -> Nu:
        """Set the task's interrupt flag (every task's on a worker)."""
        self._gate("interrupt")
        return ops.interrupt(self._ref, target)

    def cancel(self, target: object) -> Nu:
        """Raise into the body (every body on a worker)."""
        self._gate("cancel")
        return ops.cancel(self._ref, target)

    def stop(self, target: object, grace: object = None) -> nu.Object:
        """End gracefully within ``grace``; yields the Status."""
        self._gate("stop")
        return ops.stop(self._ref, target, grace)

    def kill(self, target: object) -> Nu:
        """End by force, now."""
        self._gate("kill")
        return ops.kill(self._ref, target)

    def status(self, target: object) -> nu.Object:
        """The Status of a task or worker."""
        return ops.status(self._ref, target)

    def wait(self, target: object, timeout: object = None) -> nu.Object:
        """Wait until ended, at most ``timeout``; yields the Status."""
        return ops.wait(self._ref, target, timeout)

    # --- in the body -------------------------------------------------------

    @staticmethod
    def interrupted() -> nu.Bool:
        """Whether the running task was interrupted."""
        return ops.interrupted()

    @staticmethod
    def until_interrupted() -> Nu:
        """Completes once the running task is interrupted."""
        return ops.until_interrupted()
