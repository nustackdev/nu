"""``PoolRef``: the tagged fabric ref every pool ref subclasses.

Each pool module's ref is a one-line subclass naming its fabric::

    class MyPoolRef(PoolRef):
        fabric = MyPool

``MyPoolRef()`` reads the untagged pool, ``MyPoolRef("gpu")`` the one
bound under that tag. The Context picks the binding, by its own rule: exact
tags, then fewer, then untagged. So a tagged ref with no pool at its tag
reads the untagged one, and a tagless ref never reads a tagged one. The tag
is a config child after the fabric type, so it can be computed.

The base itself, ``PoolRef()``, names no pool and refuses to build: a pool
is always named by its module's ref (or its ops and facade, which hold
one). Status and kill by handle from a process that never opened the pool
name the module too: ``<module>.status(handle)``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import FabricRef
from nu.lang.null import Null
from nu.lang.sentinels import UNSET
from nustd.pool.fabric import PoolFabric


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["PoolRef"]


class PoolRef(FabricRef):
    """The pool bound on the Context at ``tag``. Subclassed per pool, never used bare.

    Args:
        tag: the tag the pool was bound under, or a term yielding it. Omit
            it for the untagged one.

    Notes:
        - Reading it is a lookup and nothing else.
        - Slot 0 of every pool interaction, which is what satisfies the
          ``ref_slots`` law for the VOID mutators (``Interrupt``, ``Cancel``,
          ``Kill``).
        - The lookup runs against the Context where the ref sits, so a ref
          inside a run reads its carrier's own Context.

    Yields:
        The bound pool, or NULL when none is bound at that tag.

    Raises:
        TypeError: built bare, with no fabric named.
    """

    fabric = PoolFabric

    def __init__(self, tag: object = UNSET) -> None:
        if type(self).fabric is PoolFabric:
            msg = (
                "PoolRef() names no pool; use a pool module's ref or op, "
                "e.g. <module>.Pool(), or <module>.status(handle) by handle"
            )
            raise TypeError(msg)
        # Children: [fabric, tag]; the tag is always present, Literal(UNSET) when omitted.
        super().__init__(None, tag)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric, tag = children[0], children[1]

        def thunk(rt: Runtime) -> object:
            return _lookup(rt, fabric(rt), tag(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric, tag = children[0], children[1]

        async def athunk(rt: Runtime) -> object:
            return _lookup(rt, await fabric(rt), await tag(rt))

        return athunk


def _lookup(rt: Runtime, fabric: type, raw: object) -> object:
    tags = () if raw is UNSET else (raw,)
    if rt.ctx.has(fabric, *tags):
        return rt.ctx.get(fabric, *tags)
    return Null(fabric.__qualname__)
