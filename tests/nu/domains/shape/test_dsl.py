"""Tests for the Shape DSL: Shape, ShapeMeta, Slot, SlotDescriptor.

Covers class-definition mechanics — metaclass slot collection, SlotDescriptor
replacement, and Ref creation via Slot.create_ref. No substrate or runtime needed.
"""

from __future__ import annotations

import pytest

import nu
import nustd
import nustd.kv
from nu.domains.shape import dsl
from nu.domains.shape.dsl import Shape, ShapeMeta, Slot, SlotDescriptor
from nu.domains.shape.item import ItemRef
from nu.domains.shape.shape import ShapeRef


# ---------------------------------------------------------------------------
# Slot
# ---------------------------------------------------------------------------


def test_slot_stores_ref_cls_and_kwargs():
    slot = Slot(ItemRef, extra="val")
    assert slot.ref_cls is ItemRef
    assert slot.kwargs == {"extra": "val"}


def test_slot_name_is_none_before_collection():
    slot = Slot(ItemRef)
    assert slot.name is None


def test_slot_create_ref_returns_instance_of_ref_cls():
    class MyShape(Shape):
        pass

    slot = Slot(ItemRef)
    slot.name = "x"
    ref = slot.create_ref(owner_shape=MyShape)
    assert isinstance(ref, ItemRef)


def test_slot_create_ref_passes_owner_and_parent():
    class MyShape(Shape):
        pass

    parent = ItemRef("root")
    slot = Slot(ItemRef)
    slot.name = "x"
    ref = slot.create_ref(owner_shape=MyShape, parent_ref=parent)
    assert ref._owner_shape is MyShape
    assert ref._parent is parent


# ---------------------------------------------------------------------------
# ShapeMeta / Shape class definition
# ---------------------------------------------------------------------------


def test_shapemeta_collects_slots_and_replaces_with_descriptors():
    class Order(Shape):
        price = Slot(ItemRef)
        qty = Slot(ItemRef)

    assert "price" in Order._slots
    assert "qty" in Order._slots
    assert isinstance(type(Order).__mro__[0], type)


def test_shape_class_has_slot_descriptor_for_each_slot():
    class Product(Shape):
        name = Slot(ItemRef)

    desc = vars(Product).get("name")
    assert isinstance(desc, SlotDescriptor)


def test_shape_slot_names_are_set_by_metaclass():
    class Item(Shape):
        sku = Slot(ItemRef)

    assert Item._slots["sku"].name == "sku"


def test_shape_inherits_parent_slots():
    class Base(Shape):
        base_field = Slot(ItemRef)

    class Child(Base):
        child_field = Slot(ItemRef)

    assert "base_field" in Child._slots
    assert "child_field" in Child._slots


def test_shape_accessing_slot_on_class_returns_ref():
    class Widget(Shape):
        value = Slot(ItemRef)

    ref = Widget.value
    assert isinstance(ref, ItemRef)


def test_shape_ref_slot_navigation():
    class Inner(Shape):
        x = Slot(ItemRef)

    class Outer(Shape):
        inner = Slot(ShapeRef, shape_type=Inner)

    ref = Outer.inner
    assert isinstance(ref, ShapeRef)
    assert ref._shape_type is Inner


# ---------------------------------------------------------------------------
# SlotDescriptor
# ---------------------------------------------------------------------------


def test_slot_descriptor_raises_on_set():
    class S(Shape):
        field = Slot(ItemRef)

    desc = SlotDescriptor("field", S._slots["field"])
    with pytest.raises(AttributeError, match="read-only"):
        desc.__set__(object(), "oops")


def test_slot_descriptor_raises_when_accessed_on_instance():
    class S(Shape):
        field = Slot(ItemRef)

    desc = SlotDescriptor("field", S._slots["field"])
    with pytest.raises(TypeError, match="Shape class"):
        desc.__get__(object(), None)


# ---------------------------------------------------------------------------
# Slot names can't shadow ref methods
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["iter", "len", "contains", "items", "keys", "set", "exists"])
def test_a_slot_named_after_a_shape_ref_method_fails_at_class_creation(name: str) -> None:
    with pytest.raises(TypeError, match=rf"slot '{name}' clashes with .*ShapeRef\.{name}"):
        type("Bad", (Shape,), {name: Slot(ItemRef)})


def test_an_annotated_slot_is_checked_too() -> None:
    with pytest.raises(TypeError, match=r"slot 'len' clashes"):
        ShapeMeta("Bad", (Shape,), {"__annotations__": {"len": nu.mem.IntRef}})


def test_a_fabric_shape_ref_method_is_reserved_too() -> None:
    # Only the kv ShapeRef carries `lazy`; the rule reads every ShapeRef class.
    assert "lazy" not in dir(ShapeRef)
    assert "lazy" in dir(nustd.kv.ShapeRef)
    with pytest.raises(TypeError, match=r"slot 'lazy' clashes with ShapeRef\.lazy"):
        type("Bad", (Shape,), {"lazy": Slot(ItemRef)})


def test_the_reserved_names_come_from_the_classes() -> None:
    reserved = set().union(*(c._reserved for c in dsl._shape_ref_classes()))
    assert {"iter", "len", "contains", "items", "update", "on_change"} <= reserved
    assert {n for n in dir(ShapeRef) if not n.startswith("_")} <= reserved


def _public(cls: type) -> set[str]:
    return {n for n in dir(cls) if not n.startswith("_")}


def test_each_ref_class_reserves_exactly_its_public_names() -> None:
    # Read once at class creation: a name added to a Ref class later would be
    # missed by the slot check, so every Ref class loaded must still agree.
    todo, seen = [nu.Ref], set()
    while todo:
        ref_cls = todo.pop()
        if ref_cls in seen:
            continue
        seen.add(ref_cls)
        todo.extend(ref_cls.__subclasses__())
        assert ref_cls._reserved == _public(ref_cls), ref_cls.__qualname__
    assert ShapeRef in seen
    assert nustd.kv.ShapeRef in seen


class _ProbeShapeRef(ShapeRef):
    def probe_base_name(self) -> None: ...


class _ProbeShapeRefChild(_ProbeShapeRef):
    def probe_child_name(self) -> None: ...


def test_a_ref_subclass_reserves_its_bases_names_and_its_own() -> None:
    assert "probe_base_name" in _ProbeShapeRefChild._reserved
    assert "probe_child_name" in _ProbeShapeRefChild._reserved
    assert "probe_child_name" not in _ProbeShapeRef._reserved
    assert ShapeRef._reserved <= _ProbeShapeRefChild._reserved


@pytest.mark.parametrize(
    ("name", "owner"),
    [("probe_base_name", "_ProbeShapeRef"), ("probe_child_name", "_ProbeShapeRefChild")],
)
def test_a_name_from_any_shape_ref_subclass_clashes(name: str, owner: str) -> None:
    with pytest.raises(TypeError, match=rf"slot '{name}' clashes with {owner}\.{name}"):
        type("Bad", (Shape,), {name: Slot(ItemRef)})


class _Leafy(Shape):
    name = Slot(ItemRef)
    title: nu.mem.StrRef  # StrRef.title exists, but no ShapeRef has it


class _Outer(Shape):
    inner = nu.mem.ShapeRef.slot(_Leafy)


def test_names_only_a_leaf_ref_carries_stay_usable() -> None:
    assert set(_Leafy._slots) == {"name", "title"}
    ctx = nu.Context().bind(dict, {"inner": {"title": "hi"}}, _Outer)
    assert nu.run(_Outer.inner.title, ctx)[0] == "hi"


def test_inherited_slots_are_not_rechecked() -> None:
    class Base(Shape):
        a = Slot(ItemRef)

    class Child(Base):
        b = Slot(ItemRef)

    assert set(Child._slots) == {"a", "b"}


class _Named(Shape):
    seen: dict[str, object] = {}

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__()
        cls.seen = kwargs


def test_a_name_keyword_reaches_init_subclass() -> None:
    class Film(_Named, name="films.Film"):
        title = Slot(ItemRef)

    assert Film.seen == {"name": "films.Film"}
    assert Film.__name__ == "Film"
    assert set(Film._slots) == {"title"}


def test_any_class_keyword_reaches_init_subclass() -> None:
    class Kept(_Named, kind="k", depth=2):
        pass

    assert Kept.seen == {"kind": "k", "depth": 2}
