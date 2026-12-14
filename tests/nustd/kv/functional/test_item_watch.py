"""Functional tests for the length and order watches.

A list, set or kh57 dict keeps its length as its own state; an ordered or log
dict keeps its order. ``on_len_change`` and ``on_order_change`` hear that
state, and ``on_children_change`` hears the entries only.

Verifies:
- ``on_len_change`` hears an append or add, and not an element replaced in place.
- ``on_order_change`` hears a new key, and not a value replaced in place.
- ``on_children_change`` never hears the length or order state.
- Length and order watches notify with the full stored path, or what
  ``emit=`` makes of it.
"""

from __future__ import annotations

import asyncio

import nu
from nu import Shape, arun
from nustd.kv import (
    Kh57Ref,
    ListRef,
    LogDictRef,
    OrderedDictRef,
    SetRef,
    Snapshot,
    Transaction,
    memory_navigator,
)


class Space(Shape):
    tags = ListRef.slot(str)
    seen = SetRef.slot(str)
    codes = Kh57Ref.slot(str)
    ordered = OrderedDictRef.slot(int)
    logged = LogDictRef.slot(int)


S = Space


async def _heard(seed: object, change: object, write: object) -> list[tuple]:
    """The keys ``change`` hears for ``write``, opened after ``seed`` commits."""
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

    follow = Snapshot(nu.ReactEvery(change, lambda key: keep(key)))
    tree = nu.With(
        memory_navigator(),
        body=Transaction(seed)
        >> nu.DelayedDo(0.05, nu.Race(follow, nu.DelayedDo(0.02, Transaction(write)) >> settle())),
    )
    await asyncio.wait_for(arun(tree), 5.0)
    return [tuple(key) if isinstance(key, list) else key for key in heard]


async def test_len_watch_hears_a_list_append_but_not_a_replace():
    seed = S.tags.set(["a"])
    assert await _heard(seed, S.tags.on_len_change(), S.tags.append("b"))
    assert not await _heard(seed, S.tags.on_len_change(), S.tags[0].set("z"))


async def test_len_watch_hears_a_set_add():
    seed = S.seen.set({"a"})
    assert await _heard(seed, S.seen.on_len_change(), S.seen.add("b"))


async def test_len_watch_hears_a_kh57_insert():
    seed = S.codes.set_item(1, "a")
    assert await _heard(seed, S.codes.on_len_change(), S.codes.set_item(2, "b"))


async def test_order_watch_hears_a_new_key_but_not_a_replace():
    for ref in (S.ordered, S.logged):
        seed = ref.set_item("a", 1)
        assert await _heard(seed, ref.on_order_change(), ref.set_item("b", 2))
        assert not await _heard(seed, ref.on_order_change(), ref.set_item("a", 10))


async def test_len_watch_notifies_with_the_full_path_or_what_it_emits():
    seed = S.tags.set(["a"])
    heard = await _heard(seed, S.tags.on_len_change(), S.tags.append("b"))
    assert heard[0][:2] == ("/", "tags")
    emitted = await _heard(seed, S.tags.on_len_change(emit=lambda k: k[1]), S.tags.append("b"))
    assert emitted[0] == "tags"


async def test_order_watch_notifies_with_the_full_path_or_what_it_emits():
    seed = S.ordered.set_item("a", 1)
    heard = await _heard(seed, S.ordered.on_order_change(), S.ordered.set_item("b", 2))
    assert heard[0][:2] == ("/", "ordered")
    change = S.ordered.on_order_change(emit=lambda k: k[1])
    assert (await _heard(seed, change, S.ordered.set_item("b", 2)))[0] == "ordered"


async def test_children_watch_hears_entries_only():
    seed = S.tags.set(["a"])
    heard = await _heard(seed, S.tags.on_children_change(), S.tags.append("b"))
    assert heard
    assert all(key[-1] != "__len__" for key in heard)

    seed = S.ordered.set_item("a", 1)
    heard = await _heard(seed, S.ordered.on_children_change(), S.ordered.set_item("b", 2))
    assert heard
    assert all(not str(key[-1]).startswith("__") for key in heard)
