"""ProcessRef: the process fabric slot. Unbound, it reads the process the tree runs in."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import FabricRef

from .fabric import Process


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["PROCESS", "ProcessRef"]

#: The real process, what an unbound read yields.
_THIS = Process()


class ProcessRef(FabricRef):
    """The process a tree runs in: the bound ``Process``, else this one.

    One is enough: :data:`PROCESS`. The ``nustd.os`` terms read it, so every
    read of the working directory or environment shows up as a read of the
    process, and every change as a write to it.

    Yields:
        A ``Process``.
    """

    fabric = Process

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = children[0]

        def thunk(rt: Runtime) -> object:
            f = fabric(rt)
            return rt.ctx.get(f) if rt.ctx.has(f) else _THIS

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        fabric = children[0]

        async def athunk(rt: Runtime) -> object:
            f = await fabric(rt)
            return rt.ctx.get(f) if rt.ctx.has(f) else _THIS

        return athunk


#: The process slot.
PROCESS = ProcessRef()
