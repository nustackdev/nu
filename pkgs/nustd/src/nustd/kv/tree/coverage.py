"""What ``atomic`` and ``atomic_steps`` read off a term: the Shapes it touches that no bracket covers.

A kv ref belongs to its root Shape, the one its chain starts at. That Shape is
the label its bracket carries; which storage the label means is known when the
program runs. A ref in a slot its node declares as mutating is a write, any
other is a read. Mem refs are no store and never count.

A bracket covers the refs of its own Shape inside it: a ``Transaction`` reads
and writes, a ``Snapshot`` reads only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu
from nu.lang import Effect

from ..interactions.atomicity import Snapshot, Transaction
from ..refs.base import PrimitiveRef, ViewRef


if TYPE_CHECKING:
    from collections.abc import Hashable, Iterator

    from nu.lang import Nu


__all__ = ["is_bracket", "touched"]


def is_bracket(node: Nu) -> bool:
    """Whether ``node`` is a kv ``Snapshot`` or ``Transaction``."""
    return isinstance(node, (Snapshot, Transaction))


def touched(term: Nu) -> dict[Hashable | None, bool]:
    """Each Shape ``term`` touches with no bracket for it, and whether it writes there.

    In the order the term first touches them. Dynamic subtrees are opaque:
    what they touch is not known yet.
    """
    shapes: dict[Hashable | None, bool] = {}
    for shape, wrote in _uncovered(term, (), top=True):
        shapes[shape] = shapes.get(shape, False) or wrote
    return shapes


def _uncovered(
    node: Nu, around: tuple[tuple[Hashable | None, bool], ...], *, top: bool
) -> Iterator[tuple[Hashable | None, bool]]:
    """``(shape, wrote)`` per ref no bracket in ``around``, ``(scope, takes writes)`` each, covers."""
    if nu.tree.is_dynamic(node):
        return
    if is_bracket(node):
        around = (*around, (node.scope, isinstance(node, Transaction)))  # type: ignore[attr-defined]
        top = True
    else:
        for ref, wrote in _refs(node, top=top):
            shape = ref._root_shape
            if not any(scope is shape and (writes or not wrote) for scope, writes in around):
                yield shape, wrote
        top = False
    for child in nu.tree.children(node):
        yield from _uncovered(child, around, top=top)


def _refs(node: Nu, *, top: bool) -> Iterator[tuple[ViewRef | PrimitiveRef, bool]]:
    """The kv refs ``node`` itself binds, and whether as a write; at the ``top``, itself, a read."""
    if top and isinstance(node, (ViewRef, PrimitiveRef)):
        yield node, False
    for ref, effect in nu.tree.node_effects(node):
        if isinstance(ref, (ViewRef, PrimitiveRef)):
            yield ref, effect is Effect.WRITE
