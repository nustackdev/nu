"""Fabric existence query.

The dual-role read of a ``FabricRef`` yields the bound fabric or ``NULL``.
That aliases a bound ``NULL``, so existence needs an explicit query.
``FabricExists`` holds a ``FabricRef`` in a read slot and answers
whether its binding, the fabric type and any tags, is on the Context.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import ScalarQuery


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["FabricExists"]


class FabricExists(ScalarQuery):
    """Whether the binding of its ``FabricRef`` is on the Context.

    Args:
        ref: the ``FabricRef`` whose binding (``_binding``: the fabric type,
            and the tags a named ref reads under) is resolved and looked up.

    Notes:
        - Normally written as ``FabricRef(...).exists()`` rather than built by
          hand.
        - Exists because the dual-role read cannot answer the question: an
          unbound type yields NULL, and so does a type bound to NULL.
        - Answering goes through Context resolution, so a lazily bound
          factory is materialized by the check itself.

    Yields:
        True or False, never a sentinel.

    Example:
        >>> class Counter:
        ...     pass
        >>> nu.run(nu.FabricRef(Counter).exists())[0]
        False
    """

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = self._children[0]

        def thunk(rt: Runtime) -> object:
            return rt.ctx.has(*ref._binding(rt, rt.program.children[nid][0]))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = self._children[0]

        async def athunk(rt: Runtime) -> object:
            return rt.ctx.has(*(await ref._abinding(rt, rt.program.children[nid][0])))

        return athunk
