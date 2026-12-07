"""Act 1: build the index columns of a Program from a Term root.

Iterative preorder walk over the Term DAG read as a tree
(``02-structure.md``). Assigns each occurrence a dense ``nid`` and populates
``terms``, ``children``, ``parent_id``, ``path_of``, ``id_of``. A shared
Term reached by two paths becomes two distinct nids with independent
decoration.

A branch on a literal ``bool`` or ``None`` is folded on the way in: an
``If`` or ``IfDo`` whose condition is such a literal is indexed as the
branch it takes (``Noop`` for an ``IfDo`` with no ``else_``), so the dead
branch is never attributed, validated or emitted.
"""

from __future__ import annotations

from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from nu.engine.structure import Term

    from .program import Path, Program

__all__ = ["build_index"]


def folded(node: Term) -> Term:
    """``node``, or the branch it takes when it is an ``If``/``IfDo`` on a literal ``bool`` or ``None``.

    Folds again while the taken branch is itself foldable. A factory literal
    is a runtime value and is never folded.
    """
    # Here, not at the top: the core terms import the engine.
    from nu.core.conditional import If
    from nu.core.flows.control import IfDo
    from nu.core.flows.noop import Noop
    from nu.lang.literal import Literal

    while type(node) is If or type(node) is IfDo:
        cond, *branches = node._children
        if type(cond) is not Literal or cond.factory is not None:
            return node
        if cond.value is not None and not isinstance(cond.value, bool):
            return node
        if cond.value:
            node = branches[0]
        elif len(branches) > 1:
            node = branches[1]
        else:
            node = Noop()
    return node


def build_index(program: Program, root: Term) -> None:
    """Walk ``root`` in preorder; populate the structural columns on ``program``.

    Children are pushed onto the stack in reverse so they pop in slot order;
    each popped node knows its parent's nid and appends itself to that
    parent's child list. Final child lists are frozen into tuples so the
    public column is immutable.
    """
    terms = program.terms
    path_of = program.path_of
    parent_id = program.parent_id
    id_of = program.id_of
    child_lists: list[list[int]] = []

    stack: list[tuple[Term, Path, int]] = [(root, (), -1)]
    while stack:
        node, path, parent_nid = stack.pop()
        node = folded(node)
        nid = len(terms)
        terms.append(node)
        path_of.append(path)
        parent_id.append(parent_nid)
        id_of[path] = nid
        child_lists.append([])
        if parent_nid >= 0:
            child_lists[parent_nid].append(nid)
        term_children = node._children
        for slot in range(len(term_children) - 1, -1, -1):
            stack.append((term_children[slot], (*path, slot), nid))

    program.children = [tuple(c) for c in child_lists]
