"""Tests for OnAnyEach: one subscription over a member per element of a list read when it opens.

Members are hand-fired ``Feed`` subscriptions read from a mem frame; the lambda
picks the feed by its element, so each test decides which element's member
fires and with which key.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest
from _support.reactive import Body, Feed, Read, Src, seeded, start, stop, until

import nu
from nu.core.reactive.event import ReactEvery
from nu.core.reactive.level import Reconcile, ReconcileWhile
from nu.core.reactive.protocol import Subscription
from nu.core.reactive.sources.any import OnAny, OnAnyEach
from nu.lang import ScalarQuery
from nu.lang.helpers import arun


if TYPE_CHECKING:
    from nu.lang.runtime import Runtime


def _feed_of(x: object) -> nu.Nu:
    """The member for element ``x``: the seeded feed under ``Src.<x>``."""
    name = nu.Str(x)
    return nu.If(name == "a", Src.a, nu.If(name == "b", Src.b, Src.c))


def _feeds(*names: str) -> dict[str, Feed]:
    return {name: Feed() for name in names}


async def _open(term: object, feeds: dict[str, Feed]) -> Subscription:
    sub, _ = await arun(term, seeded(**feeds))
    return sub


def test_on_any_each_is_a_scalar_query_exported_at_the_top():
    assert issubclass(OnAnyEach, ScalarQuery)
    assert nu.OnAnyEach is OnAnyEach


def test_on_any_each_sync_thunk_raises():
    thunk = OnAnyEach(["a"], _feed_of)._compile(0, ())
    with pytest.raises(RuntimeError, match="OnAnyEach requires an async runtime; use arun"):
        thunk(None)


async def test_on_any_each_opens_one_member_per_element_in_order():
    feeds = _feeds("a", "b", "c")
    sub = await _open(OnAnyEach(nu.List.of("b", "a"), _feed_of), feeds)
    assert isinstance(sub, Subscription)
    heard: list = []
    sub.bind(heard.append)
    feeds["a"].fire("ka")
    feeds["b"].fire("kb")
    feeds["c"].fire("kc")  # not an element: never opened
    assert heard == ["ka", "kb"]
    sub.unbind(heard.append)
    sub.close()
    assert feeds["a"].log == feeds["b"].log == ["bind", "unbind", "close"]
    assert feeds["c"].log == []


async def test_on_any_each_reads_its_items_when_it_opens():
    feeds, picked = _feeds("a", "b"), ["a"]

    async def items(rt: Runtime) -> list:
        return list(picked)

    term = OnAnyEach(Read(items), _feed_of)
    first = await _open(term, feeds)
    picked[:] = ["b"]
    second = await _open(term, feeds)
    heard: list = []
    first.bind(heard.append)
    second.bind(heard.append)
    feeds["a"].fire(1)
    feeds["b"].fire(2)
    assert heard == [1, 2]
    first.close()
    second.close()


async def test_on_any_each_with_no_element_never_fires_and_closes():
    sub = await _open(OnAnyEach(nu.List.of(), _feed_of), {})
    sub.bind(print)
    sub.unbind(print)
    sub.close()


async def test_on_any_each_repeats_an_element_member_as_given():
    feeds = _feeds("a")
    sub = await _open(OnAnyEach(nu.List.of("a", "a"), _feed_of), feeds)
    heard: list = []
    sub.bind(heard.append)
    feeds["a"].fire("k")
    assert heard == ["k", "k"]
    sub.close()


async def test_on_any_each_takes_a_tree_that_reads_no_element():
    feeds = _feeds("a")
    sub = await _open(OnAnyEach(nu.List.of(1, 2), Src.a), feeds)
    heard: list = []
    sub.bind(heard.append)
    feeds["a"].fire("k")
    assert heard == ["k", "k"]
    sub.close()


async def test_on_any_each_closes_the_opened_members_when_a_later_one_fails():
    async def fail(rt: Runtime) -> object:
        msg = "cannot open"
        raise ConnectionError(msg)

    def member(x: object) -> nu.Nu:
        return nu.If(nu.Str(x) == "a", Src.a, Read(fail))

    feeds = _feeds("a")
    with pytest.raises(ConnectionError, match="cannot open"):
        await _open(OnAnyEach(nu.List.of("a", "x"), member), feeds)
    assert feeds["a"].log == ["close"]


async def test_law_on_any_each_over_a_literal_list_behaves_as_on_any():
    async def deliveries(change: object) -> tuple:
        feeds, seen = _feeds("a", "b"), []

        async def body(rt: Runtime, k: object) -> None:
            seen.append(k)

        task = start(ReactEvery(change, lambda k: Body(body, k)), **feeds)
        await until(lambda: all(feed.receivers for feed in feeds.values()))
        for name, key in [("a", 1), ("b", None), ("a", 3)]:
            feeds[name].fire(key)
        await until(lambda: len(seen) == 3)
        await stop(task)
        return seen, {name: feed.log for name, feed in feeds.items()}

    each = await deliveries(OnAnyEach(nu.List.of("a", "b"), _feed_of))
    fixed = await deliveries(OnAny(Src.a, Src.b))
    assert each == fixed


async def test_on_any_each_wakes_a_level_flow_from_any_member():
    feeds, passes = _feeds("a", "b"), []

    async def body(rt: Runtime) -> None:
        passes.append(len(passes))

    task = start(
        Reconcile(OnAnyEach(nu.List.of("a", "b"), _feed_of), Body(body), after=()), **feeds
    )
    await until(lambda: len(passes) == 1)
    feeds["b"].fire("kb")
    await until(lambda: len(passes) == 2)
    feeds["a"].fire("ka")
    await until(lambda: len(passes) == 3)
    await stop(task)


async def test_on_any_each_reopened_follows_a_list_that_moves():
    """The follow pattern: re-read the list, hold its members while it stands, re-open once it moved."""
    feeds, picked, passes = _feeds("a", "b"), ["a"], []

    async def items(rt: Runtime) -> list:
        return list(picked)

    async def body(rt: Runtime) -> None:
        passes.append(list(picked))

    def held(ids: nu.Nu) -> nu.Nu:
        same = nu.List(Read(items)) == nu.List(ids)
        return ReconcileWhile(OnAnyEach(ids, _feed_of), same, Body(body), after=())

    loop = nu.ForeverDo(nu.let(held, ids=Read(items)))
    task = start(loop, **feeds)
    await until(lambda: feeds["a"].receivers)
    picked[:] = ["b"]
    feeds["a"].fire("moved")
    await until(lambda: feeds["b"].receivers and not feeds["a"].receivers)
    count = len(passes)
    feeds["b"].fire("kb")
    await until(lambda: len(passes) == count + 1)
    await stop(task)
    await asyncio.sleep(0)
