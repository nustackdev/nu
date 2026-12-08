"""The entry point terms: ``EntryPoints``, the read, and ``LoadEntryPoint``, the import."""

from __future__ import annotations

import importlib
from importlib.metadata import EntryPoint, entry_points
from typing import TYPE_CHECKING

from nu.engine.structure import Declared
from nu.lang import UNSET, ScalarAction, ScalarQuery, Unset


if TYPE_CHECKING:
    from collections.abc import Callable

    import nu
    from nu.lang.runtime import Runtime


__all__ = ["EntryPoints", "LoadEntryPoint", "listed", "loaded"]


def listed(group: str, name: str | Unset = UNSET) -> tuple[EntryPoint, ...]:
    """Every entry point registered under ``group``, in installed order, read now.

    With ``name``, only those named ``name``: none when nothing installed has it.
    """
    # A package installed since the last scan shows on this one.
    importlib.invalidate_caches()
    if name is UNSET:
        return tuple(entry_points(group=str(group)))
    return tuple(entry_points(group=str(group), name=str(name)))


def loaded(ep: EntryPoint) -> object:
    """``ep``'s target, imported."""
    if not isinstance(ep, EntryPoint):
        msg = f"LoadEntryPoint takes an importlib.metadata.EntryPoint, got {type(ep).__name__}"
        raise TypeError(msg)
    importlib.invalidate_caches()
    return ep.load()


class EntryPoints(ScalarQuery):
    """Every entry point registered under ``group``, in installed order, read when it runs.

    Args:
        group: the entry point group, a str or a term yielding one.
        name: only those named ``name``. Left out, every one in the group.

    Notes:
        - A Query: it reads installed metadata and writes nothing. Import
          caches are invalidated first, so a package installed since the last
          read shows on this one.

    Yields:
        A tuple of ``importlib.metadata.EntryPoint``, each carrying its
        ``name`` and its target (``value``); empty when nothing matches.
    """

    def __init__(self, group: nu.StrArg, name: nu.StrArg | Unset = UNSET) -> None:
        if name is UNSET:
            super().__init__(group)
        else:
            super().__init__(group, name)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return listed(*(c(rt) for c in children))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            # A metadata scan is sync and quick; it runs on the loop.
            return listed(*[await c(rt) for c in children])

        return athunk


class LoadEntryPoint(ScalarAction):
    """The target of the entry point in slot 1, imported and yielded.

    Args:
        ref: The process, :data:`~.refs.PROCESS`. Written: importing changes
            what the process holds.
        ep: An ``importlib.metadata.EntryPoint``, as :class:`EntryPoints` lists
            it, or a term yielding one.

    Notes:
        - An Action, not a Query: the import runs module code and adds to
          ``sys.modules``, so the effect analysis sees a write on
          ``PROCESS`` and keeps loads in order.
        - A target that fails to import raises, as ``EntryPoint.load`` does.

    Yields:
        The object the entry point names.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, ref: nu.Nu, ep: object) -> None:
        super().__init__(ref, ep)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        _, ep = children

        def thunk(rt: Runtime) -> object:
            return loaded(ep(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        _, ep = children

        async def athunk(rt: Runtime) -> object:
            # An import is sync; it runs on the loop like any module import.
            return loaded(await ep(rt))

        return athunk
