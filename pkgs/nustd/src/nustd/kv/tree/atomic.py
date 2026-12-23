"""``atomic``: one commit around a term, its stores found from the term's own refs.

Walks the term, collects the kv refs and groups them by root Shape. Each Shape
gets one bracket around the whole term: a ``Transaction`` when the term writes
through it, a ``Snapshot`` when it only reads. The Shape is a label, resolved
when the program runs: to its own Navigator, to one of its shards, or to the
main Navigator when it has none. Labels that mean the same storage merge into
one transaction there, so one bracket per Shape is always right.

``atomic_steps`` is the same thing for a program: ``atomic`` around each step.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu

from ..interactions.atomicity import RetryOnConflict, Snapshot, Transaction
from .coverage import is_bracket, touched


if TYPE_CHECKING:
    from collections.abc import Hashable, Iterator, Mapping

    from nu.lang import Nu


__all__ = ["atomic", "bracketed"]


def _own_brackets(term: Nu) -> Iterator[Snapshot | Transaction]:
    """The kv brackets ``term`` itself is, outermost first, seen through their retries."""
    node = term
    while True:
        if is_bracket(node):
            yield node  # type: ignore[misc]
        elif not isinstance(node, RetryOnConflict):
            return
        node = nu.tree.children(node)[0]


def _inner_brackets(node: Nu) -> Iterator[tuple[Hashable | None, bool]]:
    """The scope of every bracket in ``node``, and whether it takes writes.

    One with no scope says nothing by itself: the refs in it do, and are
    counted on their own. It counts only when none is visible.
    """
    if nu.tree.is_dynamic(node):
        return
    children = nu.tree.children(node)
    if is_bracket(node):
        scope = node.scope  # type: ignore[attr-defined]
        if scope is not None or not touched(children[0]):
            yield scope, isinstance(node, Transaction)
    for child in children:
        yield from _inner_brackets(child)


def _without_retries(node: Nu, scopes: tuple[Hashable | None, ...]) -> Nu:
    """``node`` with the retries ``atomic`` put around writes to ``scopes`` taken off.

    Those transactions are part of the outer one now, and only the outermost
    commit can be lost. Kept, they would rerun the body once per level.
    """
    if nu.tree.is_dynamic(node):
        return node
    children = nu.tree.children(node)
    if isinstance(node, RetryOnConflict) and node._by_atomic:
        body = children[0]
        if isinstance(body, Transaction) and body.scope in scopes:
            return _without_retries(body, scopes)
    new = tuple(_without_retries(c, scopes) for c in children)
    if all(n is o for n, o in zip(new, children, strict=True)):
        return node
    return node.evolve(children=new)


def bracketed(term: Nu, shapes: Mapping[Hashable | None, bool]) -> Nu:
    """``term`` in one bracket per Shape of ``shapes``: a transaction where it is True, a snapshot else.

    A write is retried on conflict, unless ``term`` is a transaction already:
    whoever wrote that one decided about its retries.
    """
    body = term
    for shape, wrote in shapes.items():
        if not wrote:
            body = Snapshot(body, scope=shape)
    written = tuple(shape for shape, wrote in shapes.items() if wrote)
    if not written:
        return body
    body = _without_retries(body, written)
    first, *rest = written
    for shape in rest:
        body = Transaction(body, scope=shape)
    transaction = Transaction(body, scope=first)
    if rest:
        transaction = transaction.evolve(_together=tuple(rest))
    if any(isinstance(b, Transaction) for b in _own_brackets(term)):
        return transaction
    return RetryOnConflict(transaction).evolve(_by_atomic=True)


def atomic(term: Nu) -> Nu:
    """Brackets a term once, on just the stores it touches: one commit, one consistent read.

    The store a term writes gets a ``Transaction``, retried when a concurrent
    writer wins the commit. Each store it only reads gets a ``Snapshot``. So a
    term that writes one store and finds its key in another reads that key
    from a snapshot inside the write, and a term that only reads opens
    snapshots and nothing else. Every write lands together or none does.

    What comes back is the term inside ordinary ``Snapshot`` / ``Transaction``
    nodes, one per root Shape. Nest it freely: an ``atomic`` inside another on
    the same store is part of the outer one.

    Args:
        term: the term to bracket. Usually an op or a short run of ops, with
            no wait in it.

    Raises:
        BracketError: when it runs, before anything is read or written, if the
            Shapes it writes are in different stores. One commit lands in one
            store: bracket each write on its own. Writes in brackets inside
            the term count. Two Shapes on one store are one commit and fine.

    Notes:
        - A bracket is per root Shape, the one a ref chain starts at, however
          many refs share it. Brackets that turn out to be on one store merge.
        - Only kv refs count. ``nu.let`` and other mem writes do not make a
          term a write.
        - ``atomic(atomic(t))`` is ``atomic(t)``. A term that is a bracket
          already only gets brackets for Shapes it leaves out.
        - Brackets inside the term join its commit:
          ``atomic(atomic(a) >> atomic(b))`` is one commit. When one of them
          fails, all of it is lost, even if its error is caught inside.
        - A lost commit is retried as ``RetryOnConflict`` does, against fresh
          state, so whatever the term does outside the stores runs again. The
          last conflict is raised.
        - Over a sharded Shape each shard commits on its own; see
          ``Transaction``.
        - Brackets open on first use, so a store the term only might touch
          costs nothing when it does not.
        - Dynamic subtrees (a program loaded at run time) are opaque: they
          bracket themselves.
        - Holds its brackets for the whole term. A term that waits (a
          subscription, a sleep, a call out) belongs in ``atomic_steps``,
          which brackets each step instead.

    Yields:
        The term's own value, live views read out as plain values.

    Example:
        class Space(nu.Shape):
            cell_keys = nustd.kv.DictRef.slot(str)

        class State(nu.Shape):
            counts = nustd.kv.DictRef.slot(int)

        # writes State, reads the key from a Space snapshot: one State commit
        bump = nustd.kv.atomic(State.counts[Space.cell_keys["summary"]].set(1))
    """
    shapes = touched(term)
    if next(_own_brackets(term), None) is None:
        for scope, wrote in _inner_brackets(term):
            shapes[scope] = shapes.get(scope, False) or wrote
    return bracketed(term, shapes) if shapes else term
