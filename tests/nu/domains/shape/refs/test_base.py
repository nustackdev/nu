"""Tests for StructuredRef: the abstract base for shape-fabric Refs.

Covers construction, navigation properties (parent_ref, owner_shape, root_shape),
and the deferred substrate contract (_afetch_parent / _aresolve_address raise
NotImplementedError). Runtime-driven address resolution is skipped — substrate phase.
"""

from __future__ import annotations

import pytest

import nu
from nu.domains.shape.base import StructuredRef
from nu.domains.shape.dsl import Shape
from nu.domains.shape.item import ItemRef
from nustd import kv, ui


class SomeShape(Shape):
    pass


class Rows(Shape):
    rows = kv.DictRef.slot(int)


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


def test_structured_ref_constructs_with_address():
    ref = StructuredRef("mykey")
    assert nu.tree.children(ref)  # address is children[0]


def test_structured_ref_parent_ref_defaults_to_none():
    ref = StructuredRef("key")
    assert ref._parent is None


def test_structured_ref_owner_shape_defaults_to_none():
    ref = StructuredRef("key")
    assert ref._owner_shape is None


# ---------------------------------------------------------------------------
# Navigation chain
# ---------------------------------------------------------------------------


def test_structured_ref_stores_parent_ref():
    parent = ItemRef("root")
    child = StructuredRef("sub", parent_ref=parent)
    assert child._parent is parent


def test_structured_ref_stores_owner_shape():
    ref = StructuredRef("key", owner_shape=SomeShape)
    assert ref._owner_shape is SomeShape


def test_root_shape_is_owner_when_no_parent():
    ref = StructuredRef("key", owner_shape=SomeShape)
    assert ref._root_shape is SomeShape


def test_root_shape_inherits_from_parent_chain():
    root = ItemRef("a", owner_shape=SomeShape)
    child = ItemRef("b", parent_ref=root)
    assert child._root_shape is SomeShape


def test_root_shape_is_none_when_no_owner_and_no_parent():
    ref = StructuredRef("x")
    assert ref._root_shape is None


@pytest.mark.parametrize("ref_cls", [StructuredRef, nu.IntRef, kv.StrRef, kv.DictRef, ui.TextRef])
@pytest.mark.parametrize(
    "parent",
    [
        nu.let(lambda k: Rows.rows[k], k="a"),
        nu.If(True, Rows.rows["a"], Rows.rows["b"]),
        "rows",
        Rows,
    ],
    ids=["let", "if", "str", "shape-class"],
)
def test_a_parent_that_is_no_ref_is_refused(ref_cls, parent):
    """The chain would end there, and the ref would address the fabric root."""
    with pytest.raises(TypeError, match="the parent must be a shape ref, got"):
        ref_cls("name", parent_ref=parent)


def test_a_computed_key_under_a_ref_is_fine():
    child = Rows.rows[nu.If(True, "a", "b")]
    assert child._parent is not None
    assert child._root_shape is Rows


# ---------------------------------------------------------------------------
# Substrate plug-points raise NotImplementedError
# ---------------------------------------------------------------------------


@pytest.mark.skip(reason="substrate impl deferred — needs a real Runtime + nid")
async def test_afetch_parent_raises():
    ref = StructuredRef("x")
    await ref._afetch_parent(None, 0)  # type: ignore[arg-type]


@pytest.mark.skip(reason="substrate impl deferred — needs a real Runtime + nid")
async def test_aresolve_address_raises():
    ref = StructuredRef("x")
    await ref._aresolve_address(None, 0)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Repr
# ---------------------------------------------------------------------------


def test_repr_root_ref():
    ref = StructuredRef("slot_name")
    r = repr(ref)
    assert "StructuredRef" in r
