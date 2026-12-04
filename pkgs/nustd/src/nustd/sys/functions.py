"""Module-level ops for ``nustd.sys``: each builds its interaction and returns a Form."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.forms import Object, Tuple


if TYPE_CHECKING:
    from nu.lang import StrArg


__all__ = ["entry_points", "load_entry_point"]


def entry_points(group: StrArg) -> Tuple:
    """Every entry point registered under ``group``, read live: an ``EntryPoints`` query."""
    from .interactions import EntryPoints

    return Tuple(EntryPoints(group))


def load_entry_point(ep: object) -> Object:
    """``ep``'s target, imported: a ``LoadEntryPoint`` writing :data:`~.refs.PROCESS`."""
    from .interactions import LoadEntryPoint
    from .refs import PROCESS

    return Object(LoadEntryPoint(PROCESS, ep))
