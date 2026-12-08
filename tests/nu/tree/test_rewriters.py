"""Tests for nu.tree.rewriters: ready-made whole tree passes.

strip_forms: every Form dropped, what the tree yields unchanged, shared
subtrees kept shared, a tree without forms returned as it was.
"""

from __future__ import annotations

import nu
from nu.core.flows import Sequential
from nu.lang import Form, Literal
from nu.tree import find, strip_forms


def _forms(root):
    return find(root, lambda n: isinstance(n, Form))


def test_strip_forms_drops_every_form_and_runs_the_same():
    term = nu.Str(nu.Str("ab").upper()) + nu.Str("c")
    out = strip_forms(term)
    assert _forms(term)
    assert not _forms(out)
    assert nu.run(out)[0] == nu.run(term)[0] == "ABc"


def test_strip_forms_collapses_a_form_at_the_root():
    lit = Literal(1)
    assert strip_forms(nu.Int(nu.Object(lit))) is lit


def test_strip_forms_keeps_a_shared_subtree_shared():
    shared = Sequential(nu.Str("x"), Literal(2))
    out = strip_forms(Sequential(shared, shared))
    left, right = nu.tree.children(out)
    assert left is right
    assert not _forms(out)


def test_strip_forms_keeps_a_tree_without_forms_as_it_was():
    root = Sequential(Literal(1), Sequential(Literal(2), Literal(3)))
    assert strip_forms(root) is root
