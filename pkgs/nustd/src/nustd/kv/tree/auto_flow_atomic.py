"""The pass that decides, per branch, where a storage boundary belongs.

Writing atomicity by hand means answering the same question at every branch of
a tree - does this touch storage, and does it write - and getting it wrong in
either direction: a missing bracket leaves a read with no snapshot to resolve
against, an over-broad one holds a transaction open across work that had no
business being inside it.

The question is answerable from the tree itself. A Ref names the storage it
reads, and a node declares which of its slots it mutates. So the pass reads
both and places the boundary at the smallest branch that needs it, which is
the direct child of a Flow rather than the Flow as a whole - sibling branches
of a Sequential get their own brackets and commit independently.

The bookkeeping that makes the walk honest (which refs an enclosing bracket
already covers, which scope dominates which, and where the walk must stop
because it cannot see through a node) lives in ``coverage``, shared with
``atomic``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu
from nu.lang import Flow, Span

from ..interactions.atomicity import Snapshot, Transaction
from .coverage import covered, dominates, is_virtuals_ref, uncovered_scope


if TYPE_CHECKING:
    from collections.abc import Hashable

    from nu.lang import Nu


__all__ = ["auto_flow_atomic"]


_NONE: frozenset = frozenset()


class _Uncovered:
    """What a subtree touches that no bracket covers yet: ``(reads or writes, writes)``.

    The question ``iter_uncovered`` answers, asked once per node per pass.
    Every Flow child is asked it, and the walk asks again at each Flow above,
    so the same subtrees come up over and over: each answer is kept for the
    pass, keyed by the node and the brackets around it. The node is held with
    its answer, so a key's ``id`` is never reused while the pass runs.
    """

    def __init__(self, pass_scope: Hashable | None) -> None:
        self.pass_scope = pass_scope
        self.known: dict[tuple[int, tuple, bool], tuple[Nu, bool, bool]] = {}
        self.stores: dict[int, tuple[Nu, frozenset]] = {}

    def inert(self, node: Nu, enclosing: tuple) -> bool:
        """Whether no ref anywhere in ``node``'s subtree is one this pass would bracket.

        Counts every ref, wherever it sits, dynamic subtrees included: a
        subtree with none can hold no Flow child the pass would wrap, so the
        walk leaves it as it is.
        """
        return not any(
            uncovered_scope(store, self.pass_scope, enclosing) for store in self._reached(node)
        )

    def _reached(self, node: Nu) -> frozenset:
        """The stores refs in ``node``'s subtree root at, past the brackets inside it that cover them.

        The same for any brackets around the node, so kept per node for the pass.
        """
        hit = self.stores.get(id(node))
        if hit is not None and hit[0] is node:
            return hit[1]
        reached: frozenset = _NONE
        for c in nu.tree.children(node):
            below = self._reached(c)
            if below:
                reached = reached | below
        if isinstance(node, (Snapshot, Transaction)):
            scope = node.scope
            reached = _NONE if scope is None else reached - {scope}
        elif is_virtuals_ref(node):
            reached = reached | {node._root_shape}  # type: ignore[attr-defined]
        self.stores[id(node)] = (node, reached)
        return reached

    def __call__(self, node: Nu, enclosing: tuple, top: bool = True) -> tuple[bool, bool]:
        key = (id(node), enclosing, top)
        hit = self.known.get(key)
        if hit is not None and hit[0] is node:
            return hit[1], hit[2]
        touched, wrote = self._fold(node, enclosing, top)
        self.known[key] = (node, touched, wrote)
        return touched, wrote

    def _fold(self, node: Nu, enclosing: tuple, top: bool) -> tuple[bool, bool]:
        # The walk of ``coverage.iter_uncovered``, folded to two flags.
        if nu.tree.is_dynamic(node):
            return False, False
        touched = wrote = False
        if isinstance(node, (Snapshot, Transaction)):
            inner = (*enclosing, node.scope)
            for c in nu.tree.children(node):
                t, w = self(c, inner, True)
                touched, wrote = touched or t, wrote or w
            return touched, wrote
        for _, is_write in covered(node, self.pass_scope, enclosing, top):
            touched, wrote = True, wrote or is_write
        for c in nu.tree.children(node):
            t, w = self(c, enclosing, False)
            touched, wrote = touched or t, wrote or w
        return touched, wrote


def _wrap_kwargs(pass_scope: Hashable | None) -> dict:
    return {"scope": pass_scope} if pass_scope is not None else {}


def _effective_root_is_dyn(child: Nu) -> bool:
    """True if ``child``'s effective root (through Spans) is dynamic.

    The auto-flow pass runs on the raw Term tree, so it cannot reach into the
    compiled ``_effective_sort`` (which needs a Program). We mirror that
    walk here by hand: skip through Span bodies to reach the effective root,
    then check its declared sort.
    """
    node = child
    while isinstance(node, Span) and nu.tree.children(node):
        node = nu.tree.children(node)[0]
    return nu.tree.is_dynamic(node)


def _wrap_flow_child(child: Nu, uncovered: _Uncovered, enclosing: tuple) -> Nu:
    """Decide how a Flow's direct child gets wrapped."""
    pass_scope = uncovered.pass_scope
    if _effective_root_is_dyn(child):
        # A dynamic subtree's effect surface is opaque at compile time. Leave the
        # branch alone; the runtime dispatcher owns any atomicity concerns.
        return child

    if isinstance(child, Flow):
        # Flow child handles its own children via the recursive walk.
        return child

    if isinstance(child, (Snapshot, Transaction)):
        # External-wrap iff refs escape this brace's coverage. The recursive
        # walk has already added internal wraps for anything the descent
        # found, so anything still uncovered here needs an outer wrap.
        inner = (*enclosing, child.scope)
        touched, wrote = uncovered(nu.tree.children(child)[0], inner)
        if not touched:
            return child
        if wrote:
            return Transaction(child, **_wrap_kwargs(pass_scope))
        return Snapshot(child, **_wrap_kwargs(pass_scope))

    touched, wrote = uncovered(child, enclosing)
    if not touched:
        return child
    if wrote:
        return Transaction(child, **_wrap_kwargs(pass_scope))
    return Snapshot(child, **_wrap_kwargs(pass_scope))


def _walk(node: Nu, uncovered: _Uncovered, enclosing: tuple) -> Nu:
    if uncovered.inert(node, enclosing):
        # Nothing in here this pass brackets: nothing in it changes.
        return node
    pass_scope = uncovered.pass_scope
    if isinstance(node, (Snapshot, Transaction)):
        if dominates(node.scope, pass_scope):
            # Brace covers everything the pass cares about, skip descent.
            return node
        inner = (*enclosing, node.scope)
        new_children = tuple(_walk(c, uncovered, inner) for c in nu.tree.children(node))
        if all(n is o for n, o in zip(new_children, nu.tree.children(node), strict=True)):
            return node
        return node.evolve(children=new_children)

    if not nu.tree.children(node):
        return node

    new_children = tuple(_walk(c, uncovered, enclosing) for c in nu.tree.children(node))
    changed = any(n is not o for n, o in zip(new_children, nu.tree.children(node), strict=True))
    new_node = node.evolve(children=new_children) if changed else node

    if isinstance(new_node, Flow):
        wrapped = tuple(
            _wrap_flow_child(c, uncovered, enclosing) for c in nu.tree.children(new_node)
        )
        if any(w is not c for w, c in zip(wrapped, nu.tree.children(new_node), strict=True)):
            return new_node.evolve(children=wrapped)

    return new_node


def auto_flow_atomic(tree: Nu, scope: Hashable | None = None) -> Nu:
    """Rewrites a tree so every branch touching storage sits in the right bracket.

    Walks bottom-up and, at each Flow, replaces each direct child by a
    ``Transaction`` around it if the branch writes storage, a ``Snapshot`` if
    it only reads, and by itself if it does neither. A branch that already
    sits inside a bracket covering it is left alone. What comes back is a new
    tree; the one passed in is untouched.

    A ref counts as a write only where it sits in a slot the enclosing node
    declared as mutating. That is why the pass can tell ``ref.set(v)`` from
    the same ref read as an argument, without knowing anything about either
    node beyond its declaration.

    Args:
        tree: the tree to rewrite.
        scope: the shape whose storage this pass is about, as a tag. None,
            the default, treats every ref as in scope and tags the brackets
            it adds as unscoped. Pass a shape to run one pass per storage in
            a sharded program, each leaving the others' refs alone.

    Notes:
        - A Flow directly under a Flow is left alone. Its own children were
          already bracketed on the way up, and bracketing it again would
          merge branches that were meant to commit separately.
        - A bare subtree that is not a Flow is bracketed too, so
          ``auto_flow_atomic(some_ref)`` resolves on its own without the
          caller wiring a bracket by hand.
        - An existing bracket whose scope covers this pass stops the descent
          entirely. One with a different scope is descended into, and what it
          covers is subtracted from what the pass still has to place.
        - Dynamic subtrees are opaque: their effects are not visible until
          run time, so the pass does not descend through them and does not
          bracket them. Whatever they dispatch to owns its own atomicity.
        - Safe to run over a tree with no storage in it at all: a branch
          with no refs is returned unchanged, and a bracket around a body
          that never reads opens no handle.

    Example:
        app = nu.With(
            nustd.kv.rocksdb_navigator(".dbcounter"),
            body=nu.ParallelAsync(
                nustd.ui.serve(nustd.ui.boot(App.home) >> nustd.kv.auto_flow_atomic(ui)),
                nustd.kv.auto_flow_atomic(tick),
            ),
        )
    """
    uncovered = _Uncovered(scope)
    walked = _walk(tree, uncovered, ())
    return _wrap_flow_child(walked, uncovered, ())
