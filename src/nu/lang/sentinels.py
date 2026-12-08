"""UNSET: the internal "argument not given" marker.

UNSET is resolved where a term is built, never put in the tree: the builder
cuts the child, puts the default in its place, or hands the fabric its own
"not given" (None, or a marker of its own). The no-value value is NULL, in
``nu.lang.null``.
"""

from __future__ import annotations

from typing import TypeGuard


__all__ = [
    "UNSET",
    "Sentinel",
    "Unset",
    "is_sentinel",
]


class Sentinel:
    """Base for internal marker values."""


class Unset(Sentinel):
    """Absence marker: an argument not provided, or a value not yet set.

    Not NULL: UNSET never becomes a node, so it never flows as a value
    through the engine. Callers test ``is UNSET`` explicitly, e.g. an
    optional ``initial`` for a fold, or "no previous item yet" loop state in
    a lens. A plain Python object holding it (not a term) may be pickled to a
    worker: it unpickles to the same UNSET, so ``is UNSET`` still holds.
    """

    def __repr__(self) -> str:
        return "<UNSET>"

    def __reduce__(self) -> str:
        return "UNSET"


UNSET: Unset = Unset()


def is_sentinel(value: object) -> TypeGuard[Sentinel]:
    """True if ``value`` is any Sentinel."""
    return isinstance(value, Sentinel)
