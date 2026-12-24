"""Execution attribute: sync vs async, event-loop placement, and exec order.

A sort declares two bools: ``requires_async`` (the atom holds an async-only
operation, so it must run on a loop) and ``async_affinity`` (the atom suits an
async context). ``has_async_only_atom`` and ``has_sync_only_atom`` fold whether
a subtree forces or refuses an event loop; ``on_loop`` threads loop placement
down from the root, resolving per child under a parallel Flow. ``exec_order``
declares whether a Flow runs its children in sequence or in parallel.

A Dyn hides its inner tree from both folds. What it promises of them counts as
its own, so the tree around it is planned as if the inner one stood there.
"""

from __future__ import annotations

import sys as _sys


if _sys.version_info >= (3, 11):
    from enum import StrEnum
else:
    from enum import Enum as _Enum

    class StrEnum(str, _Enum):
        """Backport of enum.StrEnum for Python 3.10."""

        def __new__(cls, value: str) -> StrEnum:
            member = str.__new__(cls, value)
            member._value_ = value
            return member

        def __str__(self) -> str:
            return str.__str__(self)


from typing import TYPE_CHECKING

from nu.engine import Attribute, Declared, Inherited, Synthesized

from .names import Attr
from .sort import promised


if TYPE_CHECKING:
    from nu.engine import Path, Program

__all__ = ["ATTRIBUTES", "ExecOrder", "async_only_atoms"]


class ExecOrder(StrEnum):
    """Whether a Flow runs its children in sequence or in parallel."""

    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"


def _async_only(program: Program, path: Path) -> bool:
    """A node's sort requires async, or a Dyn promises such an atom, so it requires a loop."""
    return program.attr(path, Attr.REQUIRES_ASYNC) or bool(
        promised(program, path, Attr.HAS_ASYNC_ONLY_ATOM)
    )


def async_only_atoms(program: Program) -> list[str]:
    """The kinds in ``program`` that require async, by name: what to blame when it can't have a loop."""
    return sorted(
        {
            type(term).__name__
            for path, term in zip(program.path_of, program.terms, strict=True)
            if _async_only(program, path)
        }
    )


def _sync_only(program: Program, path: Path) -> bool:
    """A node's sort has no async affinity, or a Dyn promises such an atom, so it belongs off a loop."""
    return not program.attr(path, Attr.ASYNC_AFFINITY) or bool(
        promised(program, path, Attr.HAS_SYNC_ONLY_ATOM)
    )


def _any(own: bool, children: list[bool]) -> bool:
    """Fold a flag up a subtree by disjunction."""
    return own or any(children)


def _on_loop_root(program: Program, path: Path) -> bool:
    """The root runs on a loop exactly when its subtree holds an async-only atom."""
    return program.attr(path, Attr.HAS_ASYNC_ONLY_ATOM)


def _on_loop_derive(program: Program, parent: Path, slot: int, inherited: bool) -> bool:
    """Thread on_loop down; resolve per-child under a parallel parent.

    A sequential parent passes its value straight through. A parallel Flow
    resolves each child on its own subtree: an async-only child goes on the
    loop, a sync-only child goes off it, a portable child inherits.
    """
    if program.attr(parent, Attr.EXEC_ORDER) is not ExecOrder.PARALLEL:
        return inherited
    # The child's own Path, the one ``path_of`` holds: found by identity.
    child = program.path_of[program.children[program.nid_of(parent)][slot]]
    if program.attr(child, Attr.HAS_ASYNC_ONLY_ATOM):
        return True
    if program.attr(child, Attr.HAS_SYNC_ONLY_ATOM):
        return False
    return inherited


ATTRIBUTES: tuple[Attribute, ...] = (
    Declared(value=False, name=Attr.REQUIRES_ASYNC),
    Declared(value=True, name=Attr.ASYNC_AFFINITY),
    Declared(value=ExecOrder.SEQUENTIAL, name=Attr.EXEC_ORDER),
    Synthesized(
        name=Attr.HAS_ASYNC_ONLY_ATOM,
        base=_async_only,
        combine=_any,
        reads=(Attr.REQUIRES_ASYNC, Attr.SORT),
    ),
    Synthesized(
        name=Attr.HAS_SYNC_ONLY_ATOM,
        base=_sync_only,
        combine=_any,
        reads=(Attr.ASYNC_AFFINITY, Attr.SORT),
    ),
    Inherited(
        name=Attr.ON_LOOP,
        root=_on_loop_root,
        derive=_on_loop_derive,
        reads=(Attr.HAS_ASYNC_ONLY_ATOM, Attr.HAS_SYNC_ONLY_ATOM, Attr.EXEC_ORDER),
    ),
)
