"""``FabricRef``: a Ref into a Context binding.

A ``FabricRef`` names a Context binding by its resolved address (the fabric
type); a typed subclass names that class in ``fabric``. The read is the dual role:
self-yield the bound fabric (``NULL`` when unbound). Fabrics are bound on the
Context, not written through a Ref, so ``FabricRef`` is read-only *as a value*.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from nu.lang import UNSET, Ref
from nu.lang.null import Null


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.forms.primitives import Bool
    from nu.lang.runtime import Runtime


__all__ = ["FabricRef"]


class FabricRef(Ref):
    """A Ref into a Context binding, keyed by the fabric type it resolves to.

    The sole child is the address, and it resolves to a type rather than to a
    key: the read looks that type up on the Context and self-yields whatever
    instance is bound there. Nothing is ever written through this Ref -
    instances arrive on the Context from a ``Provide`` bracket, so the value
    side of a ``FabricRef`` is read-only.

    Each concrete fabric gets its own subclass carrying the type it names (any
    class, checked at class definition) in the ``fabric`` class attribute, which is what the address falls back to
    when none is passed::

        class Solana(FabricRef):
            fabric = SolanaClient

    ``Solana()`` then resolves ``SolanaClient`` from the Context. A bare
    ``FabricRef(SolanaClient)`` still works for the untyped, one-off read.

    Args:
        address: the fabric type to resolve. Defaults to the class's own
            ``fabric`` attribute; a subclass with neither raises at
            construction.
        config: children after the address, for a subclass that reads more
            than the type (a tag, a name); each may be a term.

    Notes:
        - This base reads the untagged binding only. Context resolution falls
          back from more tags to fewer, never the other way, so an instance
          bound under ``Provide(..., tag="a")`` is not reachable here. A
          subclass that wants tags carries them as children after the
          address and forwards their values to ``ctx.get`` (see
          ``nustd.pool.refs.PoolRef``).
        - A binding holding NULL and no binding at all read the same, so use
          ``.exists()`` when the difference matters.
        - The address is an ordinary Nu expression, so it can be computed
          rather than fixed at write time. ``FabricExists`` resolves it with
          the Ref's own node id, the same resolution the read performs.
        - Fabrics are for the long-lived, typed things - storage
          handles, cluster handles, clients. What an interaction hands its
          body goes through mem: a frame under a Shape, read with its refs.

    Yields:
        The bound instance.

    Example:
        >>> class Counter(nu.Fabric):
        ...     def __init__(self, start=0):
        ...         self.n = start
        >>> nu.run(nu.Provide(Counter, kwargs={"start": 5}, body=nu.FabricRef(Counter).exists()))[0]
        True

        >>> nu.run(nu.FabricRef(Counter).exists())[0]
        False
    """

    fabric: ClassVar[type | None] = None

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        named = cls.__dict__.get("fabric")
        if named is not None and not isinstance(named, type):
            msg = f"{cls.__name__}.fabric must be a class, got {named!r}"
            raise TypeError(msg)

    def __init__(self, address: object = UNSET, *config: object) -> None:
        if address is UNSET:
            address = type(self).fabric
            if address is None:
                msg = f"{type(self).__name__} has no bound fabric; pass one or set `fabric`"
                raise TypeError(msg)
        super().__init__(address, *config)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = children[0]

        def thunk(rt: Runtime) -> object:
            f = fabric(rt)
            return rt.ctx.get(f) if rt.ctx.has(f) else Null(_name(f))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = children[0]

        async def athunk(rt: Runtime) -> object:
            f = await fabric(rt)
            return rt.ctx.get(f) if rt.ctx.has(f) else Null(_name(f))

        return athunk

    def _address(self, rt: Runtime, nid: int) -> object:
        """Resolve this Ref's address; ``nid`` is the Ref's own node id."""
        return rt.eval(rt.program.children[nid][0])

    async def _aaddress(self, rt: Runtime, nid: int) -> object:
        """Async sibling of :meth:`_address`."""
        return await rt.aeval(rt.program.children[nid][0])

    def _binding(self, rt: Runtime, nid: int) -> tuple[object, ...]:
        """The fabric type and tags this Ref's binding sits under: the address alone here.

        A subclass reading a tagged binding (a named store, an index)
        overrides it with the type and its tags, so ``exists()`` asks the
        same binding the read does.
        """
        return (self._address(rt, nid),)

    async def _abinding(self, rt: Runtime, nid: int) -> tuple[object, ...]:
        """Async sibling of :meth:`_binding`."""
        return (await self._aaddress(rt, nid),)

    def is_set_falsy(self) -> Bool:
        """True when the binding holds a falsy value; False when nothing is bound. Never raises."""
        from nu.core import And, Not
        from nu.forms import Bool

        return Bool(And(self.exists(), Not(self)))

    def exists(self) -> Bool:
        """Whether this Ref's binding is on the Context, as a ``Bool``.

        Notes:
            - The plain read cannot answer this: an unbound type yields NULL
              and so does a type bound to NULL.
            - Always a bool, so it reads as one: ``.not_()``, ``.and_()``.

        Example:
            >>> class Clock: ...
            >>> nu.run(nu.context.FabricRef(Clock).exists().not_())[0]
            True
        """
        from nu.forms.primitives import Bool

        from .queries import FabricExists

        return Bool(FabricExists(self))


def _name(fabric: object) -> str:
    """The fabric type's name, as a NULL hint."""
    return getattr(fabric, "__qualname__", None) or repr(fabric)
