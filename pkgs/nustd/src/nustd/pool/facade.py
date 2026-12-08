"""``Pool``: the base every pool module's facade subclasses.

A facade binds one value, the pool's ref (its tag), and gathers the ops as
methods, the way nulog's ``Logger`` binds a stream name. Each module's
``Pool`` is two class attributes::

    class Pool(pool.Pool):
        ref = MyPoolRef
        fabric = MyPool

and the module's ops are its facade with no tag (``launch = Pool().launch``).
Every method lives once, here, so all four facades expose the same names.
A verb the fabric lacks raises ``Unsupported`` when it is called, from the
atom it builds, before a term exists: a pool without ``cancel`` fails on
``Pool().cancel(h)``, at that line. ``Pool.capabilities`` and ``Pool.kind``
read the fabric's.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from nu.lang.sentinels import UNSET, Unset

from . import ops
from .fabric import PoolFabric
from .refs import PoolRef


if TYPE_CHECKING:
    import nu
    from nu.lang import Bracket, FloatArg, NoneArg, Nu

    from .interactions import HandleArg


__all__ = ["Pool"]


class Pool:
    """A pool, addressed by tag, with every op as a method.

    Args:
        tag: the tag the pool was bound under (its preset's ``tags``), or a
            term yielding it. Omit it for the untagged one.

    Attributes:
        ref: the module's ref class (``MyPoolRef``).
        fabric: the module's fabric class (``MyPool``).
        kind: the fabric's kind.
        capabilities: the fabric's capabilities.
    """

    ref: ClassVar[type[PoolRef]] = PoolRef
    fabric: ClassVar[type[PoolFabric]] = PoolFabric
    kind: ClassVar[str] = PoolFabric.kind
    capabilities: ClassVar[frozenset[str]] = frozenset()

    __slots__ = ("_ref",)

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        cls.kind = cls.fabric.kind
        cls.capabilities = cls.fabric.capabilities

    def __init__(self, tag: object = UNSET) -> None:
        # A ref of this facade's own class is taken as is; anything else is a tag.
        self._ref = tag if isinstance(tag, self.ref) else self.ref(tag)

    def __repr__(self) -> str:
        return f"{type(self).__module__}.{type(self).__name__}({self._ref!r})"

    @property
    def at(self) -> PoolRef:
        """The ref this facade addresses: slot 0 of every term it builds."""
        return self._ref

    # --- carriers -------------------------------------------------------

    def launch(self, ctx: Bracket | Nu | Unset = UNSET) -> nu.Dict:
        """Provision a carrier and hold it; yields its carrier handle. ``ctx`` overrides the pool's."""
        return ops.launch(self._ref, ctx)

    def carriers(self) -> nu.Iterator:
        """The live held carrier handles."""
        return ops.carriers(self._ref)

    # --- runs -----------------------------------------------------------

    def dispatch(
        self, body: object, carrier: HandleArg | NoneArg = None, /, **args: object
    ) -> nu.Dict:
        """Start a run of ``body`` (on ``carrier`` when given); yields its run handle."""
        return ops.dispatch(self._ref, body, carrier, **args)

    def teleport(self, body: object, carrier: HandleArg | NoneArg = None, /, **args: object) -> Nu:
        """Start a run of ``body`` (on ``carrier`` when given) and yield its value."""
        return ops.teleport(self._ref, body, carrier, **args)

    def revoke(self, run: HandleArg) -> nu.Bool:
        """Drop a pending run; yields whether it was."""
        return ops.revoke(self._ref, run)

    def interrupt(self, run: HandleArg) -> Nu:
        """Set the run's interrupt flag; the body decides."""
        return ops.interrupt(self._ref, run)

    def cancel(self, run: HandleArg) -> Nu:
        """Raise into the run's body."""
        return ops.cancel(self._ref, run)

    # --- either ---------------------------------------------------------

    def stop(self, target: HandleArg, grace: FloatArg | NoneArg = None) -> nu.Object:
        """End a run or a carrier gracefully within ``grace``; yields its status."""
        return ops.stop(self._ref, target, grace)

    def kill(self, target: HandleArg) -> Nu:
        """End a carrier (a run's carrier) by force, now."""
        return ops.kill(self._ref, target)

    def status(self, target: HandleArg) -> nu.Object:
        """The run's or carrier's status."""
        return ops.status(self._ref, target)

    def wait(self, target: HandleArg, timeout: FloatArg | NoneArg = None) -> nu.Object:
        """Wait until ended, at most ``timeout``; yields the status."""
        return ops.wait(self._ref, target, timeout)

    # --- in a run -------------------------------------------------------

    @staticmethod
    def interrupted() -> nu.Bool:
        """Whether the running run was interrupted."""
        return ops.interrupted()

    @staticmethod
    def until_interrupted() -> Nu:
        """Completes once the running run is interrupted."""
        return ops.until_interrupted()
