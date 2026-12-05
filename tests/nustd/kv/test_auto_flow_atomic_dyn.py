"""auto_flow_atomic: MEval branches are opaque and left unwrapped.

An MEval subtree's effect surface is not visible at compile time. The
flow-based bottom-up wrapper skips any branch whose effective root
(through Spans) is an MEval: no Snapshot / Transaction wraps around it.
Non-MEval siblings are still wrapped normally.
"""

from __future__ import annotations

from _support.dyn_carriers import ConstCarrier
from _support.law_terms import Q

import nu
from nu.core.flows import Sequential as Seq
from nu.domains.shape import Shape
from nu.lang import Bracket
from nu.meta import MEval
from nustd.kv import (
    IntRef,
    Snapshot,
    Transaction,
    auto_flow_atomic,
)


class Account(Shape):
    balance = IntRef.slot()


def _write_cmd(ref):
    return ref.set(0)


def _collect(tree, cls):
    out = []
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, cls):
            out.append(node)
        if nu.tree.children(node):
            stack.extend(reversed(nu.tree.children(node)))
    return out


def test_dyn_branch_is_not_wrapped() -> None:
    ref = Account.balance
    tree = Seq(_write_cmd(ref), MEval(ConstCarrier(Q())))

    out = auto_flow_atomic(tree)

    # The Cmd branch is wrapped; the MEval branch is untouched.
    assert len(_collect(out, Transaction)) == 1
    assert isinstance(nu.tree.children(out)[1], MEval)


def test_bracket_over_dyn_is_still_skipped_via_span_lookthrough() -> None:
    ref = Account.balance
    tree = Seq(_write_cmd(ref), Bracket(MEval(ConstCarrier(Q()))))

    out = auto_flow_atomic(tree)

    # The Cmd branch is wrapped; the Bracket-wrapped-MEval branch is untouched.
    assert len(_collect(out, Transaction)) == 1
    assert isinstance(nu.tree.children(out)[1], Bracket)
    assert isinstance(nu.tree.children(nu.tree.children(out)[1])[0], MEval)
    assert len(_collect(out, Snapshot)) == 0


def test_iter_uncovered_stops_at_dyn_boundary() -> None:
    """MEval opacity: iter_uncovered must not descend into an MEval carrier.

    Refs sitting inside the carrier subtree are hidden from the wrap
    decision. Sibling branches still see their own refs normally.
    """
    from nustd.kv.tree.coverage import iter_uncovered

    ref = Account.balance
    # Bracket(ref) puts the ref in _children so a naive descent would find
    # it. Wrapped in MEval, the walker must stop at the MEval boundary.
    dyn_branch = MEval(Bracket(ref))
    sibling = _write_cmd(ref)
    tree = Seq(dyn_branch, sibling)

    # Direct check: MEval is opaque, no refs leak out.
    assert list(iter_uncovered(dyn_branch, None, ())) == []

    # Sibling still visible; wrap decision fires only on the sibling branch.
    out = auto_flow_atomic(tree)
    assert isinstance(nu.tree.children(out)[0], MEval)
    assert len(_collect(out, Transaction)) == 1


def test_dyn_inside_inner_sequential_does_not_block_outer_wrap() -> None:
    ref = Account.balance
    inner = Seq(_write_cmd(ref), MEval(ConstCarrier(Q())))
    tree = Seq(_write_cmd(ref), inner)

    out = auto_flow_atomic(tree)

    # Outer Cmd gets wrapped. The inner Flow child is left as-is at outer
    # level (Flow-child rule), but its own Cmd gets wrapped by the recursive
    # walk. The inner MEval branch stays untouched.
    txns = _collect(out, Transaction)
    assert len(txns) == 2
