"""``atomic_steps``: ``atomic`` around each step of a program.

A program waits, loops and watches; its steps are the short reads and writes in
between. A bracket belongs around a step and never around what runs steps: held
over a watch, a snapshot pins old data in the store for as long as the watch
lives, and a transaction keeps every other writer out.

What runs steps is known from a node's kind alone. A Flow runs what is in it
and a Span is transparent, so the pass goes inside both. Anything else is a step.
No interaction is known by name: one that needs something else is bracketed by
hand, and the pass keeps what is there.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu
from nu.lang import Flow, Span

from .atomic import bracketed
from .coverage import is_bracket, touched


if TYPE_CHECKING:
    from nu.lang import Nu


__all__ = ["atomic_steps"]


def atomic_steps(program: Nu) -> Nu:
    """Puts ``atomic`` around each step of a program: every step is one commit, nothing is held in between.

    Goes inside every Flow (``>>``, ``IfDo``, a loop, a watch) and every Span
    (``TryCatch``, ``With``, ``let``, a form), each child on its own,
    conditions and sources included. Anything else is a step: a
    ``Transaction`` per Shape it writes, retried on conflict, a ``Snapshot``
    per Shape it only reads, nothing if it touches no store.

    What comes back is a new tree; the one passed in is untouched. A second
    pass changes nothing.

    Args:
        program: the tree to bracket.

    Notes:
        - A watch holds nothing while it waits: its source is a step that
          subscribes and is over, its body is bracketed afresh on each change.
        - A ``Snapshot`` or ``Transaction`` already there is kept whole and
          covers its own Shape: a ``Transaction`` reads and writes, a
          ``Snapshot`` reads. A Shape it leaves out gets its bracket around it.
        - Steps that belong together are for the author to say, with
          ``atomic`` around them. That includes a ``let`` that reads, computes
          and writes: ``atomic(nu.let(lambda v: State.n.set(v + 1), v=State.n))``.
        - What leaves a bracket is read out, never a live view: bind the key
          you need, not the whole container.
        - Dynamic subtrees are opaque and stay as they are; what they load
          brackets itself.

    Example:
        app = nu.With(
            nustd.kv.rocksdb_navigator(".dbcounter"),
            body=nu.ParallelAsync(
                nustd.ui.serve(nustd.ui.boot(App.home) >> nustd.kv.atomic_steps(ui)),
                nustd.kv.atomic_steps(tick),
            ),
        )
    """
    if nu.tree.is_dynamic(program):
        return program
    if is_bracket(program) or not isinstance(program, (Flow, Span)):
        return bracketed(program, touched(program))
    children = nu.tree.children(program)
    placed = tuple(atomic_steps(child) for child in children)
    if all(new is old for new, old in zip(placed, children, strict=True)):
        return program
    return program.evolve(children=placed)
