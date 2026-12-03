"""``ExecutorRef``: the tagged fabric ref every executor ref subclasses.

``PoolRef`` (mp), ``ActorPoolRef`` (cluster), ``TaskGroupRef`` (tasks) and
``ThreadPoolRef`` (threads) are one-line subclasses naming their fabric::

    class PoolRef(ExecutorRef):
        fabric = WorkerPool

``PoolRef()`` reads the untagged pool, ``PoolRef("gpu")`` the one bound under
that tag. The tag is a config child after the fabric type, so it can be
computed.

The base itself, ``ExecutorRef()``, names no executor and refuses to build:
an executor is always named by its module's ref (or its ops and facade,
which hold one). Status and kill by handle from a process that never opened
the executor name the module too: ``nustd.cluster.status(handle)``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import FabricRef
from nu.lang.null import Null
from nu.lang.sentinels import UNSET

from .fabric import ExecutorFabric


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["ExecutorRef"]


class ExecutorRef(FabricRef):
    """The executor bound on the Context at ``tag``. Subclassed per executor, never used bare.

    Args:
        tag: the tag the executor was bound under, or a term yielding it.
            Omit it for the untagged one.

    Notes:
        - Reading it is a lookup and nothing else.
        - Slot 0 of every executor interaction, which is what satisfies the
          ``ref_slots`` law for the VOID mutators (``Interrupt``, ``Cancel``,
          ``Kill``).
        - The lookup runs against the Context where the ref sits, so a ref
          inside a dispatched body reads the worker's own Context.

    Yields:
        The bound executor, or NULL when none is bound at that tag.

    Raises:
        TypeError: built bare, with no fabric named.
    """

    fabric = ExecutorFabric

    def __init__(self, tag: object = UNSET) -> None:
        if type(self).fabric is ExecutorFabric:
            msg = (
                "ExecutorRef() names no executor; use an executor module's ref or op, "
                "e.g. nustd.mp.PoolRef() or nustd.cluster.status(handle)"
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
