"""Module-level ops for ``nustd.sys``: each builds its interaction and returns a Form."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.forms import Object, Tuple
from nu.lang import UNSET


if TYPE_CHECKING:
    from nu.lang import StrArg, Unset


__all__ = ["entry_points", "load_entry_point"]


def entry_points(group: StrArg, name: StrArg | Unset = UNSET) -> Tuple:
    """Every entry point registered under ``group``, read live: an ``EntryPoints`` query.

    With ``name``, only those named ``name``: empty when nothing installed has it.
    """
    from .interactions import EntryPoints

    if name is UNSET:
        return Tuple(EntryPoints(group))
    return Tuple(EntryPoints(group, name=name))


def load_entry_point(ep: object) -> Object:
    """``ep``'s target, imported: a ``LoadEntryPoint`` writing :data:`~.refs.PROCESS`."""
    from .interactions import LoadEntryPoint
    from .refs import PROCESS

    return Object(LoadEntryPoint(PROCESS, ep))
