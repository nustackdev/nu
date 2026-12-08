"""Act 1: build the index columns of a Program from a Term root.

Iterative preorder walk over the Term DAG read as a tree
(``02-structure.md``). Assigns each occurrence a dense ``nid`` and populates
``terms``, ``children``, ``parent_id``, ``path_of``, ``id_of``. A shared
Term reached by two paths becomes two distinct nids with independent
decoration.

Every node is folded on the way in (:meth:`~nu.engine.structure.Term._fold`):
a node that reduces at build time, a branch on a literal condition say, is
indexed as what it reduces to, so a dead branch is never attributed,
validated or emitted.
"""

from __future__ import annotations

from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from nu.engine.structure import Term

    from .program import Path, Program

__all__ = ["build_index"]


def folded(node: Term) -> Term:
    """``node``, or what it folds to, folded again until it holds."""
    while (into := node._fold()) is not node:
        node = into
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
    held = program._nid_of_held
    last: dict[int, int] = {}
    child_lists: list[list[int]] = []

    stack: list[tuple[Term, Path, int]] = [(root, (), -1)]
    while stack:
        node, path, parent_nid = stack.pop()
        node = folded(node)
        nid = len(terms)
        terms.append(node)
        path_of.append(path)
        parent_id.append(parent_nid)
        held[id(path)] = nid
        last[id(node)] = nid
        child_lists.append([])
        if parent_nid >= 0:
            child_lists[parent_nid].append(nid)
        term_children = node._children
        for slot in range(len(term_children) - 1, -1, -1):
            stack.append((term_children[slot], (*path, slot), nid))

    program.children = [tuple(c) for c in child_lists]
    program._last_of = [last[id(t)] for t in terms]
