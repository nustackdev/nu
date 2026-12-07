"""Ordering ops: a keyed, ordered collection of children, on Row, Column, a flowing Grid and List.

A key is the child's identity and stays with it; where it draws is a place
in the container's order, which the browser keeps. ``insert``, ``move``,
``remove``, ``truncate``, ``keep`` and ``set_order`` each ship one frame that
the browser applies to the order it holds, so the server never needs to know
which children are there:

- until one of them runs, children draw in the default order: positions by
  number, names in the order first written
- the first one writes the order down as it is drawn, and from then on the
  container keeps it: a key nothing placed (a child written later) draws
  after the placed ones, in the default order among themselves
- ``insert`` and ``move`` change one place, nothing else is rewritten;
  ``at`` counts places from the front
- ``remove``, ``truncate`` and ``keep`` drop children and their places
  together. ``ref[k].erase()`` drops the child only: its place stays, so a
  child written there again comes back where it was

Per child layout (``grow``, ``align_self``, ...) is keyed by the same keys,
so it moves with its child. A placed grid has places of its own (``[r, c]``)
and refuses every op here.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu
from nu.lang.sentinels import UNSET
from nustd.ui.core import ItemRef, Send, check_key


if TYPE_CHECKING:
    from nu.lang import Nu
    from nu.lang.args import IntArg, ListArg
    from nustd.ui.core import Ref


__all__ = [
    "InsertItem",
    "KeepItems",
    "MoveItem",
    "OrderItems",
    "Ordered",
    "RemoveItem",
    "TruncateItems",
]


# Each op ships a frame on the container itself; the browser applies it to
# the order it keeps. Keys go out as the text segment the child sits at
# (``0`` -> ``"0"``), the same text its address ships as: each op's payload
# turns them to text when it runs.


def _checked_keys(owner: str, keys: object) -> list[object]:
    """``keys`` when it is a list of keys, else raise ``TypeError``.

    Each key goes out as the text segment of a child, so a position and its
    text name one child here: only what can name none (None, a bool) is
    refused.
    """
    if isinstance(keys, (str, bytes)) or not isinstance(keys, (list, tuple)):
        msg = f"{owner} takes a list of keys, not {keys!r}"
        raise TypeError(msg)
    for k in keys:
        if k is None or isinstance(k, bool):
            msg = f"{owner} takes no {k!r} key; use an int position or a str name"
            raise TypeError(msg)
    return list(keys)


def _checked(check: Nu | None, op: Nu) -> Nu:
    """``op``, after ``check`` when there is one."""
    return op if check is None else check >> op


CheckedKeys = nu.host(_checked_keys, name="CheckedKeys")


def _position_checked(owner: str, value: object) -> Nu:
    """Refuse ``value`` when it runs and is no position: an int >= 0."""
    is_int = nu.Bool(nu.IsInstance(value, int)).and_(nu.Bool(nu.IsInstance(value, bool)).not_())
    return nu.RaiseIf(
        is_int.not_(), owner, ": at is a position (int), not ", nu.Repr(value), exc_cls=TypeError
    ) >> nu.RaiseIf(
        nu.Int(value) < 0,
        owner,
        ": at counts from the front, use a position >= 0, not ",
        value,
        exc_cls=IndexError,
    )


class _PlacedOp(Send):
    """A child op that names a place: ``at`` a position, or ``before``/``after`` a key.

    Children ``[ref, key, value, anchor]``, or ``[ref, key, anchor]`` when
    the anchor is None (the end). The anchor is always the last child.
    """

    def __init__(self, ref: Ref, key: object, anchor: str | Nu | None, value: object) -> None:
        if anchor is None:
            super().__init__(ref, key, anchor)
        else:
            super().__init__(ref, key, value, anchor)

    def _frame_payload(self, values: list[object]) -> object:
        *values, anchor = values
        payload: dict[str, object] = {"key": str(values[0])}
        if anchor == "at":
            payload["at"] = int(values[1])  # type: ignore[call-overload]
        elif anchor is not None:
            payload[str(anchor)] = str(values[1])
        return payload


class InsertItem(_PlacedOp):
    """Give ``key`` a place; a key already placed moves there.

    Payload ``{key, at | before | after}``, none of the three meaning the
    end. A place may come before its child: the child drawn there later
    shows in it.
    """


class MoveItem(_PlacedOp):
    """Move the child at ``key`` to a new place. Same payload as ``InsertItem``."""


class RemoveItem(Send):
    """Drop the child at ``key`` and its place. A key the container does not have is a no-op."""

    def _frame_payload(self, values: list[object]) -> object:
        return {"key": str(values[0])}


class TruncateItems(Send):
    """Keep the first ``count`` places, drop every child after them."""

    def _frame_payload(self, values: list[object]) -> object:
        return {"count": int(values[0])}  # type: ignore[call-overload]


class KeepItems(Send):
    """Keep the children at ``keys`` where they are, drop every other one."""

    def _frame_payload(self, values: list[object]) -> object:
        return {"keys": [str(k) for k in values[0]]}  # type: ignore[attr-defined]


class OrderItems(Send):
    """Put the children at ``keys`` first, in that order; the rest keep theirs after."""

    def _frame_payload(self, values: list[object]) -> object:
        return {"keys": [str(k) for k in values[0]]}  # type: ignore[attr-defined]


class Ordered:
    """The ordering ops, for a container whose children are keyed and ordered."""

    def _check_ordered(self, op: str) -> None:
        """Refuse ``op`` when this container has no order of keys (a placed grid)."""

    def insert(
        self,
        item: object,
        *,
        at: IntArg = UNSET,
        before: object = UNSET,
        after: object = UNSET,
    ) -> Nu:
        """Give a child a place: at the end, ``at`` a position, or ``before``/``after`` a key.

        ``item`` is a key (``"k"``, ``3``) or a child of this container
        (``row["k"].to(CardRef)``, or ``row["k"]`` with ``item=``). A key
        only places: the child shows there once something writes it. A
        typed child is brought on screen too, as declared, right after it is
        placed. A key already placed moves.
        """
        self._check_ordered("insert")
        child: ItemRef | None = None
        if isinstance(item, ItemRef):
            child = item
            item = self._key_of_child(item)  # type: ignore[attr-defined]
        key = self._key("insert", item)
        check, anchor = self._anchor("insert", at, before, after)
        place = _checked(check, InsertItem(self, key, *anchor))  # type: ignore[arg-type]
        if child is None or type(child) is ItemRef:
            return place
        return place >> child.init()

    def move(
        self,
        key: object,
        *,
        at: IntArg = UNSET,
        before: object = UNSET,
        after: object = UNSET,
    ) -> Nu:
        """Move the child at ``key``: to the end, ``at`` a position, or ``before``/``after`` a key.

        Only its place changes; the child and every other place stay as
        they are.
        """
        self._check_ordered("move")
        key = self._key("move", key)
        check, anchor = self._anchor("move", at, before, after)
        return _checked(check, MoveItem(self, key, *anchor))  # type: ignore[arg-type]

    def remove(self, key: object) -> Nu:
        """Drop the child at ``key`` and its place. A key the container does not have is a no-op."""
        self._check_ordered("remove")
        return RemoveItem(self, self._key("remove", key))  # type: ignore[arg-type]

    def truncate(self, count: IntArg) -> Nu:
        """Keep the first ``count`` places and drop every child after them.

        Raises ``ValueError`` when it runs on a count below 0 or a bool.
        """
        self._check_ordered("truncate")
        owner = f"{self._owner_name()}.truncate"  # type: ignore[attr-defined]
        bad = nu.Bool(nu.IsInstance(count, bool)).or_(nu.Int(count) < 0)
        check = nu.RaiseIf(
            bad, owner, " takes a count >= 0, not ", nu.Repr(count), exc_cls=ValueError
        )
        return check >> TruncateItems(self, count)  # type: ignore[arg-type]

    def keep(self, keys: ListArg[object]) -> Nu:
        """Keep the children at ``keys`` where they are and drop every other one."""
        self._check_ordered("keep")
        return KeepItems(self, self._keys("keep", keys))  # type: ignore[arg-type]

    def set_order(self, keys: ListArg[object]) -> Nu:
        """Put the children at ``keys`` first, in that order; the rest keep theirs after.

        Ships ``order_items``: it orders a container's children. A
        DataTable's ``set_order`` is another op (``set_order``) on its rows.
        """
        self._check_ordered("set_order")
        return OrderItems(self, self._keys("set_order", keys))  # type: ignore[arg-type]

    def _key(self, op: str, key: object) -> object:
        owner = f"{self._owner_name()}.{op}"  # type: ignore[attr-defined]
        return check_key(
            owner,
            key,
            positions=self._positions,  # type: ignore[attr-defined]
            names=self._names,  # type: ignore[attr-defined]
            parts=self._parts,  # type: ignore[attr-defined]
        )

    def _keys(self, op: str, keys: object) -> Nu:
        """``keys``, checked as a list of keys when it runs."""
        return CheckedKeys(f"{self._owner_name()}.{op}", keys)  # type: ignore[attr-defined]

    def _anchor(
        self, op: str, at: object, before: object, after: object
    ) -> tuple[Nu | None, tuple[str | None, object]]:
        """The anchor ``(name, value)`` an op ships, and the check it runs first, if any."""
        owner = self._owner_name()  # type: ignore[attr-defined]
        given = [
            (n, v) for n, v in (("at", at), ("before", before), ("after", after)) if v is not UNSET
        ]
        if len(given) > 1:
            names = " and ".join(n for n, _ in given)
            msg = f"{owner}.{op} takes one of at, before, after, not {names}"
            raise TypeError(msg)
        if not given:
            return None, (None, None)
        name, value = given[0]
        if name == "at":
            return _position_checked(f"{owner}.{op}", value), (name, value)
        return None, (name, self._key(op, value))
