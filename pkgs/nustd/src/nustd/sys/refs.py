"""ProcessRef: the Ref naming the running process, what a ``LoadEntryPoint`` writes."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from nu.lang import Ref


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["PROCESS", "ProcessRef"]


class ProcessRef(Ref):
    """The running process's import state. One is enough: :data:`PROCESS`.

    Notes:
        - Nothing to bind: like the stdio refs it names something the
          process already has. It exists so an import shows up as a write
          under the effect analysis (``nu.tree.writes``), keeping loads
          ordered and never folded as pure.

    Yields:
        ``sys.modules``, the modules the process holds.
    """

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return sys.modules

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return sys.modules

        return athunk


#: The running process.
PROCESS = ProcessRef()
