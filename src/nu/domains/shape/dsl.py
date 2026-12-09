"""Declaring shapes: a Shape class names its slots, and each slot builds a ref.

``Slot`` is the factory, ``ShapeMeta`` collects slots at class-definition time,
and ``SlotDescriptor`` hands out a fresh ref on every class access. A slot may
also declare what its ref holds; that declaration is handed to the ref's
constructor as ``type_info``, and it is the one place a ref's declared types
live. Slot props are handed over the same way (``slot_props``), so a ref can see
what its slot declared.

A slot is written two ways, and both give the same ref with the same typing:

- **Explicit**: ``orders = nustd.kv.DictRef.slot(Order, key=int)``. The ref
  class's ``slot`` builds the ``Slot`` and its declaration.
- **Annotation**: ``orders: nustd.kv.DictRef[int, Order]``. The metaclass reads
  the annotation, synthesizes the ``Slot`` and declares the same ``TypeInfo``
  from it. A bare ref class (``name: nustd.kv.StrRef``) synthesizes a plain
  ``Slot``.

A bare Shape annotation (``rel: Order``) cannot name the fabric, so it needs an
explicit ``= <fabric>.ShapeRef.slot(Order)``; alone it is an error. Any other
annotation synthesizes nothing and only declares the type, next to an explicit
slot. When both spellings are written, the explicit declaration wins.

Example::

    class Profile(nu.Shape):
        name: nustd.kv.StrRef
        tags: nustd.kv.ListRef[str]
        orders: nustd.kv.DictRef[int, Order]
        rel: Order = nustd.kv.ShapeRef.slot(Order)
        events = nustd.kv.Kh57Ref.slot(int)
"""

from __future__ import annotations

import sys
import typing
from abc import ABCMeta
from typing import Any, ClassVar, Generic, TypeVar

from nu.domains.shape.base import StructuredRef
from nu.lang import UNSET, Ref, Unset
from nu.lang.typeinfo import TypeInfo


__all__ = [
    "Shape",
    "ShapeMeta",
    "Slot",
    "SlotDescriptor",
]

_RefT = TypeVar("_RefT")


class Slot(Generic[_RefT]):
    """Factory carrying a Ref class and kwargs; create_ref produces the Ref."""

    def __init__(
        self,
        ref_cls: type[_RefT],
        props: dict[str, object] | None = None,
        type_info: TypeInfo | None = None,
        **kwargs: object,
    ) -> None:
        self.name: str | None = None
        self.ref_cls = ref_cls
        self.kwargs = kwargs
        self.props: dict[str, object] = props or {}
        self._owner_cls: type | None = None
        self._type_info = type_info
        # Set once the owner's annotations resolved and named nothing for this
        # slot: a slot read on every ref built off it asks only once.
        self._no_annotation = False

    def create_ref(
        self,
        owner_shape: type[Shape] | None,
        parent_ref: StructuredRef | None = None,
        *,
        address: object | Unset = UNSET,
    ) -> _RefT:
        """Instantiate the Ref, wiring owner_shape and parent_ref.

        ``address`` is the slot's own name unless given: ``ItemRef.to`` builds
        a slot spec at the address it re-kinds, which is no slot name at all
        (and may be ``None``, a key like any other).
        """
        kwargs = dict(self.kwargs)
        ti = self._resolve_type_info()
        if ti is not None:
            kwargs["type_info"] = ti
        if self.props:
            # Already normalized by the ref class's ``slot()``: handed over as
            # they are, so the ref does not normalize them a second time.
            kwargs["slot_props"] = dict(self.props)
        return self.ref_cls(  # type: ignore[call-arg]
            self.name if address is UNSET else address,
            owner_shape=owner_shape,
            parent_ref=parent_ref,
            **kwargs,
        )

    def _resolve_type_info(self) -> TypeInfo | None:
        """What the slot declares its ref holds: explicit, else read off the annotation.

        The annotation is resolved lazily and memoized. Fails soft: if forward
        refs in the annotations can't be resolved yet, returns ``None`` this
        time and retries on next access.
        """
        if self._type_info is not None:
            return self._type_info
        if self._no_annotation or self._owner_cls is None or self.name is None:
            return None
        try:
            hints = typing.get_type_hints(self._owner_cls)
        except NameError:
            return None
        ann = hints.get(self.name)
        if ann is None:
            self._no_annotation = True
            return None
        self._type_info = TypeInfo.from_annotation(ann)
        return self._type_info

    def __repr__(self) -> str:
        return f"<Slot name={self.name!r} ref_cls={self.ref_cls.__name__}>"


class SlotDescriptor:
    """Descriptor that returns a Ref when a slot name is accessed on a Shape class."""

    def __init__(self, name: str, slot: Slot) -> None:
        self.name = name
        self.slot = slot

    def __get__(self, obj: object, objtype: type[Shape] | None = None) -> StructuredRef:
        """Return a Ref rooted at objtype for this slot."""
        if objtype is None:
            raise TypeError("SlotDescriptor requires a Shape class")
        return self.slot.create_ref(owner_shape=objtype, parent_ref=None)  # type: ignore[return-value]

    def __set__(self, obj: object, value: object) -> None:
        """Slots are read-only structure definitions."""
        raise AttributeError(
            f"Cannot set slot '{self.name}': slots are read-only structure definitions"
        )


if sys.version_info >= (3, 11):
    _ABCMeta = ABCMeta
else:
    from abc import _abc_init  # type: ignore[attr-defined]

    class _ABCMeta(ABCMeta):
        """``ABCMeta`` as 3.11 has it, the class name positional-only.

        3.10's takes it by keyword too, so a ``name=`` class keyword collided.
        """

        def __new__(
            mcs,
            cls_name: str,
            bases: tuple[type, ...],
            namespace: dict[str, object],
            /,
            **kwargs: object,
        ) -> type:
            cls = super(ABCMeta, mcs).__new__(mcs, cls_name, bases, namespace, **kwargs)
            _abc_init(cls)
            return cls


class ShapeMeta(_ABCMeta):
    """Metaclass that collects Slot definitions and replaces them with SlotDescriptors."""

    def __new__(
        mcs,
        cls_name: str,
        bases: tuple[type, ...],
        namespace: dict[str, object],
        /,
        **kwargs: object,
    ) -> type:
        """Build the Shape class, collecting explicit + annotation-synthesized Slots.

        The class name is positional-only and the class keywords go on to
        ``__init_subclass__``, so a Shape can take any keyword, ``name`` included.
        """
        slots: dict[str, Slot] = {}
        for base in bases:
            if hasattr(base, "_slots"):
                slots.update(base._slots)

        for field_name, value in list(namespace.items()):
            if isinstance(value, Slot):
                value.name = field_name
                slots[field_name] = value

        namespace["_slots"] = slots
        cls = super().__new__(mcs, cls_name, bases, namespace, **kwargs)

        own_annotations = namespace.get("__annotations__", {})
        if own_annotations:
            try:
                hints = typing.get_type_hints(cls)
            except NameError:
                hints = {}
            for field_name in own_annotations:
                if field_name in slots or field_name.startswith("_"):
                    continue
                ann = hints.get(field_name)
                if ann is None:
                    continue
                synth = _synthesize_slot(ann, cls, field_name)
                if synth is not None:
                    synth.name = field_name
                    synth._owner_cls = cls
                    slots[field_name] = synth

        for value in namespace.values():
            if isinstance(value, Slot) and value._owner_cls is None:
                value._owner_cls = cls

        inherited = {n for base in bases for n in getattr(base, "_slots", {})}
        _check_slot_names(
            cls_name,
            {n: s for n, s in slots.items() if n not in inherited},
            cls._slot_host_refs(),  # type: ignore[attr-defined]
        )

        for field_name, slot in slots.items():
            setattr(cls, field_name, SlotDescriptor(field_name, slot))
        return cls


def _shape_ref_classes() -> list[type[Ref]]:
    """Every ShapeRef class defined so far: the nu blueprint and each fabric's."""
    from nu.domains.shape.shape import ShapeRef

    found: list[type[Ref]] = []
    todo: list[type[Ref]] = [ShapeRef]
    while todo:
        ref_cls = todo.pop()
        if ref_cls not in found:
            found.append(ref_cls)
            todo.extend(ref_cls.__subclasses__())
    return found


def _check_slot_names(
    shape: str,
    slots: dict[str, Slot],
    host_refs: tuple[tuple[type[Ref], frozenset[str]], ...] = (),
) -> None:
    """Refuse a slot named after a method or attribute of a ref.

    A slot is reached as an attribute of the shape ref above it
    (``User.profile.email``), and that lookup goes through the ref's own
    attributes first: a slot named ``len`` or ``iter`` would silently reach the
    ref method instead. The reserved names are read off every ShapeRef class
    defined so far, the nu blueprint and each fabric's (the class a nested
    shape slot produces), so they follow the surface as it grows, and off
    ``host_refs``: the refs a fabric reaches this shape's slots through
    (``Shape._slot_host_refs``), each with the names it answers with the slot
    itself and so leaves free.
    """
    shape_refs = [(ref_cls, frozenset()) for ref_cls in _shape_ref_classes()]
    for field_name in slots:
        for ref_cls, free in (*shape_refs, *host_refs):
            if field_name in free:
                continue
            if field_name in ref_cls._reserved:
                msg = (
                    f"Shape {shape}: slot {field_name!r} clashes with "
                    f"{ref_cls.__qualname__}.{field_name}. A slot is reached as an "
                    f"attribute of its ref, so `ref.{field_name}` would reach the "
                    f"ref's own {field_name!r}, not the slot. Rename the slot "
                    f"(e.g. {field_name + '_'!r})"
                )
                raise TypeError(msg)


def _synthesize_slot(ann: object, cls: type, field_name: str) -> Slot | None:
    """Synthesize a ``Slot`` from a Shape-slot annotation, if the shape allows.

    A ref class, bare or parametric, becomes a ``Slot`` of that class; its type
    arguments are the slot's declaration, read back through the annotation. A
    ref whose constructor needs one of them (``ShapeRef[Order]``) takes it from
    its ``_slot_kwargs_from_type_args``. Returns ``None`` when the annotation
    does not name a ref. Raises ``TypeError`` for a ref that is not a
    ``StructuredRef`` (only those take a place in a Shape), and for a bare Shape
    annotation, since it cannot name the fabric.
    """
    origin = typing.get_origin(ann)
    ref_cls = ann if origin is None else origin

    if isinstance(ref_cls, type) and issubclass(ref_cls, Ref):
        if not issubclass(ref_cls, StructuredRef):
            msg = (
                f"{cls.__name__}.{field_name}: {ref_cls.__name__} is not a structured ref, "
                f"so it cannot be a Shape slot"
            )
            raise TypeError(msg)
        if origin is None:
            return Slot(ref_cls)
        kwargs: dict[str, Any] = ref_cls._slot_kwargs_from_type_args(typing.get_args(ann))
        return Slot(ref_cls, **kwargs)

    if isinstance(ann, type) and hasattr(ann, "_slots") and not issubclass(ann, Ref):
        msg = (
            f"Bare Shape annotation {cls.__name__}.{field_name}: "
            f"{ann.__name__!r} requires an explicit `.slot()` naming the "
            f"fabric, e.g. `= nu.ShapeRef.slot({ann.__name__})`."
        )
        raise TypeError(msg)

    return None


class Shape(metaclass=ShapeMeta):
    """Declarative structure definition using Slots. Never instantiated.

    Slots are replaced by SlotDescriptors at class-definition time.
    All access is at class level; Shape instances are never created.

    Example::

        class Profile(nu.Shape):
            name: nu.StrRef
            age: nu.IntRef

        class User(nu.Shape):
            name: nu.StrRef
            profile: Profile = nu.ShapeRef.slot(Profile)

        User.name            # -> Ref
        User.profile.age     # -> Ref (nested via ShapeRef.__getattr__)
    """

    _slots: ClassVar[dict[str, Slot]] = {}

    @classmethod
    def _slot_host_refs(cls) -> tuple[tuple[type[Ref], frozenset[str]], ...]:
        """Refs this shape's slots are reached through as attributes, beyond ShapeRef.

        A fabric whose shapes are reached through a ref of its own (ui's
        container refs) names it here, with the names that ref answers with the
        slot itself, so slot names are checked against its surface too. Each
        entry is ``(ref_cls, free_names)``. None by default.
        """
        return ()
