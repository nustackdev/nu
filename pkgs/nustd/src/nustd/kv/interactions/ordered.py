"""Ordered dict atoms: place, move and read the ends of an ordered collection.

An ``OrderedDictRef`` names a container whose ids keep the order they were
placed in. These atoms are the ordering side of it: two put a new id next to
an existing one, two move an id next to another, two read the ends. Mapping
reads and writes go through the ordinary dict ops.

Every atom takes the container Ref at slot 0 and its ids as ordinary children,
so an id can be another Ref read at run time rather than a value fixed when
the tree was written. Each one is a single view method call, so it costs one
round trip when the view is proxied.

None is written directly in normal use. ``OrderedDictRef.insert_before``,
``insert_after``, ``move``, ``first`` and ``last`` build them, already wrapped
in the ``Object`` form. A log dict keeps an order too, the order its ids were
first set, so ``LogDictRef.first`` and ``last`` read its ends with the same two
atoms.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from nu.engine.structure import Declared
from nu.lang import Command, ScalarQuery
from nu.lang.null import is_null
from nu.lang.sentinels import UNSET


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime
    from nustd.kv.refs.base import ViewRef
    from virtuals.views import FractionalIndexedDictViewBase, LogIndexedDictViewBase


__all__ = [
    "OrderedFirst",
    "OrderedInsertAfterCmd",
    "OrderedInsertBeforeCmd",
    "OrderedLast",
    "OrderedMoveAfterCmd",
    "OrderedMoveBeforeCmd",
]


def _child_nid(rt: Runtime, nid: int, slot: int) -> int:
    return rt.program.children[nid][slot]


def _guard_ids(*ids: object) -> None:
    """Refuse a NULL id before the view is touched, as ``SetItem`` does."""
    for i in ids:
        if is_null(i):
            raise ValueError("cannot write with a NULL operand")


class _InsertBase(Command):
    """Shared base: fetch the view, then place ``id`` next to ``anchor``.

    Subclasses differ only in ``_after``, which picks the side of the anchor.
    Children are ``(ref, anchor, id, value)``.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _after: bool = False

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("ViewRef", self._children[0])
        _ref_thunk, anchor_thunk, id_thunk, value_thunk = children
        after = self._after

        def thunk(rt: Runtime) -> None:
            anchor = anchor_thunk(rt)
            key = id_thunk(rt)
            value = value_thunk(rt)
            _guard_ids(anchor, key)
            if is_null(value):
                raise ValueError("cannot write with a NULL operand")
            view = cast("FractionalIndexedDictViewBase", ref._fetch(rt, _child_nid(rt, nid, 0)))
            if after:
                view.insert_after(anchor, key, value)
            else:
                view.insert_before(anchor, key, value)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("ViewRef", self._children[0])
        _ref_thunk, anchor_thunk, id_thunk, value_thunk = children
        after = self._after

        async def athunk(rt: Runtime) -> None:
            anchor = await anchor_thunk(rt)
            key = await id_thunk(rt)
            value = await value_thunk(rt)
            _guard_ids(anchor, key)
            if is_null(value):
                raise ValueError("cannot write with a NULL operand")
            view = cast(
                "FractionalIndexedDictViewBase", await ref._afetch(rt, _child_nid(rt, nid, 0))
            )
            if after:
                view.insert_after(anchor, key, value)
            else:
                view.insert_before(anchor, key, value)

        return athunk


class OrderedInsertBeforeCmd(_InsertBase):
    """Adds a new id directly before an id already in the collection.

    Args:
        ref: the ordered container Ref to write to.
        anchor: the id to place the new one in front of.
        id: the id to add.
        value: what the id holds; a plain mapping is decomposed under it.

    Notes:
        - ``anchor``, ``id`` and ``value`` are children, so each may be a Ref
          read at run time; a raw value is wrapped as a Literal.
        - Raises ValueError when ``id`` is already present or any operand
          reads NULL, and KeyError when ``anchor`` is not present. None of
          these is swallowed.
        - Declares slot 0 as a mutation position, so ``auto_flow_atomic``
          braces the branch in a Transaction.
        - Never creates the container: the anchor has to exist already, so
          the first id goes in with ``set_item``.

    Yields:
        Nothing.

    Example:
        app = nu.With(
            nustd.kv.memory_navigator(),
            body=nustd.kv.Transaction(
                OrderedInsertBeforeCmd(Board.cells, "c2", "c1", True)
            ),
        )
    """

    _after = False


class OrderedInsertAfterCmd(_InsertBase):
    """Adds a new id directly after an id already in the collection.

    Same contract as ``OrderedInsertBeforeCmd``, placed on the other side of
    ``anchor``.

    Args:
        ref: the ordered container Ref to write to.
        anchor: the id to place the new one behind.
        id: the id to add.
        value: what the id holds; a plain mapping is decomposed under it.

    Yields:
        Nothing.
    """

    _after = True


class _MoveBase(Command):
    """Shared base: fetch the view, then move ``id`` next to ``neighbour``.

    Subclasses differ only in ``_after``, which picks the side of the
    neighbour. Children are ``(ref, id, neighbour)``.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")
    _after: bool = False

    def _place(self, view: object, key: object, neighbour: object) -> None:
        if self._after:
            view.move_after(key, neighbour)  # type: ignore[attr-defined]
        else:
            view.move_before(key, neighbour)  # type: ignore[attr-defined]

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("ViewRef", self._children[0])
        _ref_thunk, id_thunk, neighbour_thunk = children

        def thunk(rt: Runtime) -> None:
            key, neighbour = id_thunk(rt), neighbour_thunk(rt)
            _guard_ids(key, neighbour)
            self._place(ref._fetch(rt, _child_nid(rt, nid, 0)), key, neighbour)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("ViewRef", self._children[0])
        _ref_thunk, id_thunk, neighbour_thunk = children

        async def athunk(rt: Runtime) -> None:
            key, neighbour = await id_thunk(rt), await neighbour_thunk(rt)
            _guard_ids(key, neighbour)
            self._place(await ref._afetch(rt, _child_nid(rt, nid, 0)), key, neighbour)

        return athunk


class OrderedMoveBeforeCmd(_MoveBase):
    """Moves an id already in the collection directly before another id.

    The value under the id is untouched; only its place changes.

    Args:
        ref: the ordered container Ref to write to.
        id: the id to move.
        before: the id to land in front of.

    Notes:
        - ``id`` and ``before`` are children, so each may be a Ref read at
          run time; a raw value is wrapped as a Literal.
        - Raises ValueError when either operand reads NULL, and KeyError
          when either id is absent.
        - Moving an id next to itself, or to where it already is, is a no-op.
        - Declares slot 0 as a mutation position, so ``auto_flow_atomic``
          braces the branch in a Transaction.

    Yields:
        Nothing.

    Example:
        app = nu.With(
            nustd.kv.memory_navigator(),
            body=nustd.kv.Transaction(OrderedMoveBeforeCmd(Board.cells, "c3", "c1")),
        )
    """

    _after = False


class OrderedMoveAfterCmd(_MoveBase):
    """Moves an id already in the collection directly after another id.

    Same contract as ``OrderedMoveBeforeCmd``, placed on the other side.

    Args:
        ref: the ordered container Ref to write to.
        id: the id to move.
        after: the id to land behind.

    Yields:
        Nothing.
    """

    _after = True


class _EdgeBase(ScalarQuery):
    """Shared base: fetch the view and read one end of the order.

    Subclasses differ only in ``_last``. One seek, whatever the size. The view
    keeps the order and reads its ends (``first()`` / ``last()``): an ordered
    dict view or a log dict view. Children are ``(ref)`` or ``(ref, default)``;
    a default is forwarded to the view, which decides when it applies.
    """

    _last: bool = False

    def __init__(self, ref: object, default: object = UNSET) -> None:
        if default is UNSET:
            super().__init__(ref)
        else:
            super().__init__(ref, default)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("ViewRef", self._children[0])
        default_thunk = children[1] if len(children) > 1 else None
        last = self._last

        def thunk(rt: Runtime) -> object:
            view = cast(
                "FractionalIndexedDictViewBase | LogIndexedDictViewBase",
                ref._fetch(rt, _child_nid(rt, nid, 0)),
            )
            end = view.last if last else view.first
            if default_thunk is None:
                return end()
            return end(default_thunk(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("ViewRef", self._children[0])
        default_thunk = children[1] if len(children) > 1 else None
        last = self._last

        async def athunk(rt: Runtime) -> object:
            view = cast(
                "FractionalIndexedDictViewBase | LogIndexedDictViewBase",
                await ref._afetch(rt, _child_nid(rt, nid, 0)),
            )
            end = view.last if last else view.first
            if default_thunk is None:
                return end()
            return end(await default_thunk(rt))

        return athunk


class OrderedFirst(_EdgeBase):
    """Reads the first id of an ordered collection, in one seek.

    Args:
        ref: the ordered or log container Ref to read.
        default: yielded when there is no first id: the collection is empty
            or was never written. Optional; a child, so it may be a Ref or
            NULL. Leave it out to raise instead.

    Notes:
        - Cost is one seek, independent of how many ids the collection holds.
        - Without a default, raises IndexError on an empty collection, as
          ``seq[0]`` does, and ContainerNotFoundError on a never-written one.
        - Safe on a Snapshot: a missing container is never created.

    Yields:
        The first id, or ``default``.

    Example:
        app = nu.With(
            nustd.kv.memory_navigator(),
            body=nustd.kv.Snapshot(OrderedFirst(Board.cells)),
        )
    """

    _last = False


class OrderedLast(_EdgeBase):
    """Reads the last id of an ordered collection, in one seek.

    Same contract as ``OrderedFirst``, from the other end.

    Args:
        ref: the ordered or log container Ref to read.
        default: yielded when there is no last id. Optional, as on
            ``OrderedFirst``.

    Yields:
        The last id, or ``default``.
    """

    _last = True
