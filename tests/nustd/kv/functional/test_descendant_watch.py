"""Functional tests for descendant watches reaching into nested containers.

A descendant pattern names logical addresses (keys, fields, ``"*"``). Some
containers keep their children below a layer of their own (ordered and log
dicts), which is private layout: the views layer drops it before matching
and delivers the logical key, so a pattern crosses them as it crosses a
plain dict.

Verifies:
- A pattern through an ordered dict and a log dict hears a row's field write,
  as one through a plain dict does, and the key heard is the logical path.
- ``"*"`` over a shape's fields reaches a nested ordered dict among them.
- A pattern on the ordered dict itself, and a pattern that stops above it,
  still hear what they name.
- A pattern names an exact depth: a write deeper than it is not heard.
"""

from __future__ import annotations

import asyncio

import pytest

import nu
from nu import Shape, arun
from nustd.kv import (
    DictRef,
    IntRef,
    LogDictRef,
    OrderedDictRef,
    Snapshot,
    StrRef,
    Transaction,
    memory_navigator,
)


class Entry(Shape):
    name = StrRef.slot()
    size = IntRef.slot()


class Children(Shape):
    title = StrRef.slot()
    ordered = OrderedDictRef.slot(Entry)
    logged = LogDictRef.slot(Entry)
    plain = DictRef.slot(Entry)


class Space(Shape):
    entries = DictRef.slot(Children)


ROW = {"name": "a", "size": 1}
P = Space.entries["p"]


async def _heard(change: object, write: object) -> list[tuple]:
    """The keys ``change`` hears for ``write``, made after the rows are in place.

    The watch opens a while after the seed commits, so the seed's own
    notifications are delivered before anyone listens.
    """
    heard: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        heard.append(value)

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    async def settle() -> None:
        for _ in range(20):
            if heard:
                return
            await asyncio.sleep(0.01)

    seed = Transaction(
        P.title.set("t")
        >> P.ordered.set_item("c", ROW)
        >> P.logged.set_item("c", ROW)
        >> P.plain.set_item("c", ROW)
    )
    follow = Snapshot(nu.ReactEvery(change, lambda key: keep(key)))
    tree = nu.With(
        memory_navigator(),
        body=seed
        >> nu.DelayedDo(0.05, nu.Race(follow, nu.DelayedDo(0.02, Transaction(write)) >> settle())),
    )
    await asyncio.wait_for(arun(tree), 5.0)
    return [tuple(key) for key in heard]


async def _hears(change: object, write: object) -> bool:
    """Whether ``change`` hears ``write`` at all."""
    return bool(await _heard(change, write))


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["ordered", "logged", "plain"])
async def test_a_pattern_through_a_nested_dict_hears_a_row_field(field) -> None:
    change = Space.entries.on_descendants_change("*", field, "*", "name")
    heard = await _heard(change, P[field]["c"].name.set("b"))
    assert heard[:1] == [("/", "entries", "p", field, "c", "name")]


@pytest.mark.asyncio
async def test_a_literal_pattern_through_an_ordered_dict() -> None:
    change = Space.entries.on_descendants_change("p", "ordered", "c", "name")
    assert await _hears(change, P.ordered["c"].name.set("b"))


@pytest.mark.asyncio
async def test_a_field_wildcard_reaches_an_ordered_dict_among_the_fields() -> None:
    change = Space.entries.on_descendants_change("*", "*", "*", "size")
    assert await _hears(change, P.ordered["c"].size.set(2))


@pytest.mark.asyncio
async def test_a_field_wildcard_still_hears_a_leaf_field() -> None:
    assert await _hears(Space.entries.on_descendants_change("*", "*"), P.title.set("u"))


@pytest.mark.asyncio
async def test_a_pattern_on_the_ordered_dict_itself() -> None:
    change = P.ordered.on_descendants_change("*", "name")
    assert await _hears(change, P.ordered["c"].name.set("b"))


@pytest.mark.asyncio
async def test_a_new_row_is_heard_at_its_own_depth() -> None:
    change = Space.entries.on_descendants_change("*", "ordered", "*", "name")
    assert await _hears(change, P.ordered.set_item("d", ROW))


@pytest.mark.asyncio
async def test_a_pattern_ending_at_the_rows_hears_one_being_added() -> None:
    change = Space.entries.on_descendants_change("*", "ordered", "*")
    heard = await _heard(change, P.ordered.set_item("d", ROW))
    assert heard[:1] == [("/", "entries", "p", "ordered", "d")]


@pytest.mark.asyncio
async def test_another_field_is_not_heard() -> None:
    change = Space.entries.on_descendants_change("*", "ordered", "*", "name")
    assert not await _hears(change, P.ordered["c"].size.set(2))
