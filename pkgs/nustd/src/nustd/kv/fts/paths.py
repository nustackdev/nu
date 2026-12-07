"""RefPaths: a kv ref's logical and physical paths, below its store's root."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from nu.lang import ScalarQuery

from ..refs.base import (
    _VirtualsRefBase,
)
from ..refs.point import PointRef


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["RefPaths"]


class RefPaths(ScalarQuery):
    r"""A kv ref's two paths below its store's root: the one a reader writes and the one it is stored at.

    Args:
        ref: a kv ref, a leaf or a container.

    Notes:
        - Pure navigation: nothing is read and the ref need not be stored.
        - The paths are equal unless a composite view (a log, ordered or
          indexed dict) sits above the ref: those keep their children under
          a data-layer segment that only the physical path holds.

    Yields:
        ``{"logical": tuple, "physical": tuple}``.

    Example:
        nustd.kv.RefPaths(History.runs["r1"].status)
        # {"logical": ("runs", "r1", "status"),
        #  "physical": ("runs", "data", "r1", "status")}
    """

    def __init__(self, ref: object) -> None:
        if not isinstance(ref, _VirtualsRefBase) or isinstance(ref, PointRef):
            raise TypeError(f"RefPaths takes a kv ref, got {ref!r}")
        super().__init__(ref)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("_VirtualsRefBase", self._children[0])

        def thunk(rt: Runtime) -> dict[str, tuple]:
            logical, physical = ref._paths(rt, rt.program.children[nid][0])
            return {"logical": logical, "physical": physical}

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("_VirtualsRefBase", self._children[0])

        async def athunk(rt: Runtime) -> dict[str, tuple]:
            logical, physical = await ref._apaths(rt, rt.program.children[nid][0])
            return {"logical": logical, "physical": physical}

        return athunk
