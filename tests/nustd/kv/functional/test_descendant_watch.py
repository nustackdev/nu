"""Functional tests for descendant watches reaching into nested containers.

A descendant pattern names stored segments (keys, fields, ``"*"``). Ordered
and log dicts keep their entries one step under their own site, as a plain
dict does, so a pattern crosses them as it crosses a plain dict.

Verifies:
- A pattern through an ordered dict and a log dict hears a row's field write,
  as one through a plain dict does, and the key heard is the stored path.
- ``"*"`` over a shape's fields reaches a nested ordered dict among them.
- A pattern on the ordered dict itself, and a pattern that stops above it,
  still hear what they name.
- A pattern names an exact depth: a write deeper than it is not heard.
- A child watch hears the child's whole subtree but not its move; a children
  watch hears an entry put or deleted but not a field under one, nor a move.
- Every watch kind notifies with the full stored path by default; ``emit=``
  hands on what it makes of the path instead.
- A children watch and a ``("*", field)`` watch emitting the child's key, the
  one ``keys()`` reads: ``ReactLatestEach`` over both, started from
  ``keys()``, keeps one run per child.
- ``emit`` is a function given the real key tuple: a plain callable, or a
  term yielding one (a let slot, a picked value), evaluated when the watch
  opens. A term yielding something else is refused there; a plain
  non-callable at build.
- An ``emit`` that raises drops that notice and reports to the loop's
  exception handler; the watch keeps delivering.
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


async def _heard(change: object, write: object, around: object = None) -> list[tuple]:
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
        >> P.ordered.set_item("e", ROW)
        >> P.logged.set_item("c", ROW)
        >> P.plain.set_item("c", ROW)
    )
    follow = Snapshot(nu.ReactEvery(change, lambda key: keep(key)))
    race = nu.Race(follow, nu.DelayedDo(0.02, Transaction(write)) >> settle())
    if around is not None:
        race = around(race)
    tree = nu.With(memory_navigator(), body=seed >> nu.DelayedDo(0.05, race))
    await asyncio.wait_for(arun(tree), 5.0)
    return [tuple(key) if isinstance(key, list) else key for key in heard]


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


# ---------------------------------------------------------------------------
# Child watches on the same rows: what each one names
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_child_watch_hears_a_field_deep_in_the_child() -> None:
    assert await _hears(P.ordered.on_child_change("c"), P.ordered["c"].name.set("b"))


@pytest.mark.asyncio
async def test_a_child_watch_does_not_hear_the_child_moving() -> None:
    assert not await _hears(P.ordered.on_child_change("c"), P.ordered.move("c", after="e"))


@pytest.mark.asyncio
async def test_a_child_watch_notifies_with_the_full_path() -> None:
    heard = await _heard(P.ordered.on_child_change("c"), P.ordered["c"].name.set("b"))
    assert heard == [("/", "entries", "p", "ordered", "c", "name")]


@pytest.mark.asyncio
async def test_a_literal_pattern_notifies_with_the_full_path() -> None:
    change = Space.entries.on_descendants_change("p", "ordered", "c", "name")
    heard = await _heard(change, P.ordered["c"].name.set("b"))
    assert heard == [("/", "entries", "p", "ordered", "c", "name")]


@pytest.mark.asyncio
async def test_a_children_watch_hears_an_entry_put_and_deleted() -> None:
    change = P.ordered.on_children_change()
    assert await _hears(change, P.ordered.set_item("d", ROW))
    assert await _hears(change, P.ordered.del_item("c"))


@pytest.mark.asyncio
async def test_a_children_watch_does_not_hear_a_field_under_an_entry() -> None:
    assert not await _hears(P.ordered.on_children_change(), P.ordered["c"].name.set("b"))


@pytest.mark.asyncio
async def test_a_children_watch_does_not_hear_a_move() -> None:
    assert not await _hears(P.ordered.on_children_change(), P.ordered.move("c", after="e"))


@pytest.mark.asyncio
async def test_a_children_watch_notifies_with_the_full_path() -> None:
    heard = await _heard(P.ordered.on_children_change(), P.ordered.set_item("d", ROW))
    assert heard == [("/", "entries", "p", "ordered", "d")]


@pytest.mark.asyncio
async def test_a_field_watch_notifies_with_the_full_path() -> None:
    change = P.ordered.on_descendants_change("*", "name")
    heard = await _heard(change, P.ordered["c"].name.set("b"))
    assert heard == [("/", "entries", "p", "ordered", "c", "name")]


@pytest.mark.asyncio
async def test_a_view_watch_notifies_with_full_paths() -> None:
    heard = await _heard(P.plain.on_change(), P.plain["c"].name.set("b"))
    assert heard == [("/", "entries", "p", "plain", "c", "name")]


# ---------------------------------------------------------------------------
# emit: what a watch hands on in place of the path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_children_watch_emits_the_child_key() -> None:
    change = P.ordered.on_children_change(emit=lambda k: k[-1])
    assert await _heard(change, P.ordered.set_item("d", ROW)) == ["d"]


@pytest.mark.asyncio
async def test_a_field_watch_emits_what_the_star_matched() -> None:
    change = P.ordered.on_descendants_change("*", "name", emit=lambda k: k[-2])
    assert await _heard(change, P.ordered["c"].name.set("b")) == ["c"]


@pytest.mark.asyncio
async def test_a_child_watch_emits() -> None:
    change = P.ordered.on_child_change("c", emit=lambda k: k[-1])
    assert await _heard(change, P.ordered["c"].name.set("b")) == ["name"]


@pytest.mark.asyncio
async def test_a_view_watch_emits() -> None:
    change = P.plain.on_change(emit=lambda k: k[-2])
    assert await _heard(change, P.plain["c"].name.set("b")) == ["c"]


@pytest.mark.asyncio
async def test_a_leaf_watch_emits() -> None:
    change = P.title.on_change(emit=lambda k: k[-1])
    assert await _heard(change, P.title.set("u")) == ["title"]


def _last(key: tuple) -> object:
    return key[-1]


def _second_last(key: tuple) -> object:
    return key[-2]


class Pick(Shape):
    emit = nu.ObjectRef.slot()


@pytest.mark.asyncio
async def test_emit_takes_a_plain_callable_as_no_tree_child() -> None:
    change = P.ordered.on_children_change(emit=_last)
    assert len(change._children) == 1
    assert await _heard(change, P.ordered.set_item("d", ROW)) == ["d"]


@pytest.mark.asyncio
async def test_emit_takes_a_let_slot_holding_a_callable() -> None:
    change = P.ordered.on_children_change(emit=Pick.emit)
    assert len(change._children) == 2
    around = lambda body: nu.let(Pick, body, emit=_last)  # noqa: E731
    assert await _heard(change, P.ordered.set_item("d", ROW), around) == ["d"]


@pytest.mark.asyncio
async def test_a_leaf_watch_emits_through_a_let_slot() -> None:
    around = lambda body: nu.let(Pick, body, emit=_last)  # noqa: E731
    assert await _heard(P.title.on_change(emit=Pick.emit), P.title.set("u"), around) == ["title"]


@pytest.mark.asyncio
async def test_emit_takes_a_term_picking_a_callable() -> None:
    pick = nu.Callable(nu.Dict({"last": _last, "row": _second_last}).get_item("row"))
    change = P.ordered.on_descendants_change("*", "name", emit=pick)
    assert await _heard(change, P.ordered["c"].name.set("b")) == ["c"]


@pytest.mark.asyncio
async def test_emit_refuses_a_term_yielding_no_callable_at_open() -> None:
    change = P.ordered.on_children_change(emit=nu.Str("k"))
    with pytest.raises(TypeError, match="OnChildrenChange: emit must yield a callable"):
        await _heard(change, P.ordered.set_item("d", ROW))


def test_emit_refuses_a_plain_non_callable() -> None:
    with pytest.raises(TypeError, match="emit takes a callable"):
        P.ordered.on_children_change(emit="k")


@pytest.mark.asyncio
async def test_emit_gets_the_real_key_tuple() -> None:
    change = P.ordered.on_children_change(emit=lambda k: (type(k).__name__, k[-1]))
    assert await _heard(change, P.ordered.set_item("d", ROW)) == [("tuple", "d")]


def _refuse_bad(key: tuple) -> object:
    if key[-1] == "bad":
        raise ValueError("bad key")
    return key[-1]


@pytest.mark.asyncio
async def test_an_emit_that_raises_drops_the_notice_and_keeps_the_watch() -> None:
    reported: list[dict] = []
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(lambda _loop, context: reported.append(context))
    try:
        heard: list = []

        @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
        def keep(value: object) -> None:
            heard.append(value)

        @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
        async def settle() -> None:
            for _ in range(50):
                if heard:
                    return
                await asyncio.sleep(0.01)

        change = P.ordered.on_children_change(emit=_refuse_bad)
        follow = Snapshot(nu.ReactEvery(change, lambda key: keep(key)))
        writes = (
            nu.DelayedDo(0.02, Transaction(P.ordered.set_item("bad", ROW)))
            >> nu.DelayedDo(0.02, Transaction(P.ordered.set_item("d", ROW)))
            >> settle()
        )
        tree = nu.With(
            memory_navigator(),
            body=Transaction(P.title.set("t")) >> nu.DelayedDo(0.05, nu.Race(follow, writes)),
        )
        await asyncio.wait_for(arun(tree), 5.0)
        await asyncio.sleep(0)
    finally:
        loop.set_exception_handler(None)
    assert heard == ["d"]
    assert len(reported) == 1
    assert isinstance(reported[0]["exception"], ValueError)
    assert "OnChildrenChange" in reported[0]["message"]


# ---------------------------------------------------------------------------
# A follower over the children: one run per child, whatever woke it
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_react_latest_each_keeps_one_run_per_child_from_keys_and_both_watches() -> None:
    live: dict[object, int] = {}
    most: dict[object, int] = {}
    starts: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    async def hold(key: object) -> None:
        starts.append(key)
        live[key] = live.get(key, 0) + 1
        most[key] = max(most.get(key, 0), live[key])
        try:
            await asyncio.Event().wait()
        finally:
            live[key] -= 1

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    async def settle() -> None:
        for _ in range(100):
            if starts.count("c") >= 3 and "d" in starts:
                return
            await asyncio.sleep(0.01)

    rows = P.ordered
    change = nu.OnAny(
        rows.on_children_change(emit=lambda k: k[-1]),
        rows.on_descendants_change("*", "name", emit=lambda k: k[-2]),
    )
    follow = Snapshot(nu.ReactLatestEach(change, lambda key: hold(key), initial=rows.keys()))
    writes = (
        nu.DelayedDo(0.05, Transaction(rows["c"].name.set("b")))
        >> nu.DelayedDo(0.05, Transaction(rows.set_item("c", ROW)))
        >> nu.DelayedDo(0.05, Transaction(rows.set_item("d", ROW)))
        >> settle()
    )
    seed = Transaction(rows.set_item("c", ROW) >> rows.set_item("e", ROW))
    tree = nu.With(memory_navigator(), body=seed >> nu.DelayedDo(0.05, nu.Race(follow, writes)))
    await asyncio.wait_for(arun(tree), 5.0)
    # Started from keys(), then restarted by a field write and an entry put:
    # always the emitted child key, never two runs of one child at once.
    assert set(starts) == {"c", "e", "d"}
    assert starts.count("c") >= 3
    assert all(n == 1 for n in most.values())
    assert all(n == 0 for n in live.values())
