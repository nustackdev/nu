"""Tests for ReactLatestEach, driven end to end against a hand-fired subscription.

Its whole contract is which run a notification restarts: that key's, and no
other. Also: the initial read starts runs for the keys already there, after
subscribing, and one key's error ends that key's run only.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest
from _support.reactive import FEED, Body, Feed, Read, settle_loop, start, stop, until

import nu
from nu.core.reactive.event import ReactLatest, ReactLatestEach
from nu.domains.shape import Shape
from nu.domains.shape.item import ItemRef
from nu.lang import Attr, Control
from nu.lang.helpers import compile, validate
from nustd.kv import IntRef


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


def test_react_latest_each_is_control():
    assert issubclass(ReactLatestEach, Control)


def test_react_latest_each_constructs():
    change = ItemRef("sub")
    body = ItemRef("body")
    # [change, body, initial]: initial defaults to no keys.
    assert len(nu.tree.children(ReactLatestEach(change, body))) == 3


# ---------------------------------------------------------------------------
# Law validation: a Control driving a mutating body validates. Structural;
# no substrate needed.
# ---------------------------------------------------------------------------


class _Sensor(Shape):
    n = IntRef.slot()


def _validate(term: object) -> None:
    validate(compile(term))  # raises ValidationError on any failure


def test_react_latest_each_validates_with_mutating_body():
    _validate(ReactLatestEach(_Sensor.n.on_change(), _Sensor.n.set(_Sensor.n + 1)))


def test_react_latest_each_mirrors_react_latest_metadata():
    body = _Sensor.n.set(_Sensor.n + 1)
    each = compile(ReactLatestEach(_Sensor.n.on_change(), body))
    latest = compile(ReactLatest(_Sensor.n.on_change(), body))
    assert each.attr(each.root, Attr.REQUIRES_ASYNC) == latest.attr(
        latest.root, Attr.REQUIRES_ASYNC
    )
    # Both take a trailing ``initial`` child as a param.
    assert each.attr(each.root, Attr.PARAM_SLOTS) == latest.attr(latest.root, Attr.PARAM_SLOTS)


def test_react_latest_each_sync_thunk_raises():
    r = ReactLatestEach(ItemRef("sub"), ItemRef("body"))
    thunk = r._compile(0, ())
    with pytest.raises(RuntimeError, match="async"):
        thunk(None)


# ---------------------------------------------------------------------------
# Behaviour
# ---------------------------------------------------------------------------


def _latest_each(body: Callable) -> ReactLatestEach:
    return ReactLatestEach(FEED, lambda k: Body(body, k))


def _parked(log: list) -> Callable:
    """A body that logs its start, parks forever, and logs its end when cancelled."""

    async def body(rt: Runtime, k: object) -> None:
        key = k
        log.append(("start", key))
        try:
            await asyncio.Event().wait()
        finally:
            log.append(("end", key))

    return body


async def test_react_latest_each_restarts_only_that_key():
    feed, log = Feed(), []
    task = start(_latest_each(_parked(log)), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    feed.fire("b")
    await until(lambda: len(log) == 2)
    feed.fire("a")
    await until(lambda: len(log) == 4)
    # a's stale run was fully unwound before its fresh one began; b never moved.
    assert log == [("start", "a"), ("start", "b"), ("end", "a"), ("start", "a")]
    await stop(task)


async def test_react_latest_each_finished_run_leaves_and_runs_again_on_the_next_change():
    feed, runs = Feed(), []

    async def body(rt: Runtime, k: object) -> None:
        runs.append(k)

    task = start(_latest_each(body), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    await until(lambda: runs == ["a"])
    await asyncio.sleep(0.01)
    assert not task.done()
    feed.fire("a")
    await until(lambda: runs == ["a", "a"])
    await stop(task)


async def test_react_latest_each_restart_does_not_revive_a_run_that_ended():
    feed, log = Feed(), []
    unwinding, release_a, release_b = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def body(rt: Runtime, k: object) -> None:
        key = k
        log.append(("start", key))
        if key == "b":
            await release_b.wait()
            log.append(("done", key))
            return
        try:
            await asyncio.Event().wait()
        finally:
            unwinding.set()
            await release_a.wait()  # a slow unwind, during which b finishes
            log.append(("end", key))

    task = start(_latest_each(body), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    feed.fire("b")
    await until(lambda: len(log) == 2)
    feed.fire("a")
    await asyncio.wait_for(unwinding.wait(), 2)
    release_b.set()
    await until(lambda: ("done", "b") in log)
    release_a.set()
    await until(lambda: log[-1] == ("start", "a"))
    await asyncio.sleep(0.02)
    # b ended on its own while a unwound; a's rebirth did not bring b back.
    assert log == [("start", "a"), ("start", "b"), ("done", "b"), ("end", "a"), ("start", "a")]
    await stop(task)


async def test_react_latest_each_collapses_a_burst_on_one_key_and_keeps_the_others():
    feed, log = Feed(), []
    unwinding, gate = asyncio.Event(), asyncio.Event()

    async def body(rt: Runtime, k: object) -> None:
        key = k
        log.append(("start", key))
        try:
            await asyncio.Event().wait()
        finally:
            if key == "a" and not unwinding.is_set():
                unwinding.set()
                await gate.wait()
            log.append(("end", key))

    task = start(_latest_each(body), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    await until(lambda: log == [("start", "a")])
    feed.fire("a")
    await asyncio.wait_for(unwinding.wait(), 2)
    for key in ("a", "b", "a"):
        feed.fire(key)
    await asyncio.sleep(0.01)
    # b did not wait for a's unwind.
    await until(lambda: ("start", "b") in log)
    gate.set()
    await until(lambda: log.count(("start", "a")) == 2)
    await asyncio.sleep(0.02)
    # One restart for a, one birth for b, nothing replayed.
    assert log == [("start", "a"), ("start", "b"), ("end", "a"), ("start", "a")]
    await stop(task)


async def test_react_latest_each_gives_each_run_a_fresh_frame():
    feed, seen = Feed(), []

    async def record(rt: Runtime, k: object) -> None:
        seen.append(k)

    async def park(rt: Runtime) -> None:
        await asyncio.Event().wait()

    def body(k: nu.Nu) -> nu.Nu:
        return Body(record, k) >> k.set("clobbered") >> Body(park)

    task = start(ReactLatestEach(FEED, body), feed=feed)
    await until(lambda: feed.receivers)
    for n, key in enumerate(("a", "b", "a"), 1):
        feed.fire(key)
        await until(lambda n=n: len(seen) == n)
    # No run sees what an earlier run wrote to its frame, its own key
    # included, even though every run overwrites it and a's second run
    # follows a's first.
    assert seen == ["a", "b", "a"]
    await stop(task)


def _caught(errors: list) -> None:
    """Route the loop's exception handler into ``errors`` for this test."""
    asyncio.get_running_loop().set_exception_handler(lambda loop, c: errors.append(c))


async def test_react_latest_each_body_error_ends_that_key_only():
    feed, log, errors = Feed(), [], []
    _caught(errors)

    async def body(rt: Runtime, k: object) -> None:
        key = k
        log.append(("start", key))
        if key == "boom":
            raise ValueError("boom")
        try:
            await asyncio.Event().wait()
        finally:
            log.append(("end", key))

    task = start(_latest_each(body), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    await until(lambda: log == [("start", "a")])
    feed.fire("boom")
    await until(lambda: errors)
    # The error was reported, the flow and the sibling kept going.
    assert isinstance(errors[0]["exception"], ValueError)
    assert "'boom'" in errors[0]["message"]
    assert not task.done()
    assert ("end", "a") not in log
    # The next notification for the failed key starts it fresh.
    feed.fire("boom")
    await until(lambda: len(errors) == 2)
    assert log.count(("start", "boom")) == 2
    await stop(task)
    assert feed.closed


async def test_react_latest_each_error_while_unwinding_still_restarts_the_key():
    feed, starts, errors = Feed(), [], []
    _caught(errors)

    async def body(rt: Runtime, k: object) -> None:
        starts.append(k)
        try:
            await asyncio.Event().wait()
        finally:
            if len(starts) == 1:
                raise ValueError("unwind")

    task = start(_latest_each(body), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    await until(lambda: starts == ["a"])
    feed.fire("a")
    await until(lambda: starts == ["a", "a"])
    await until(lambda: errors)
    # The stale run's unwind error was reported; the notification it was
    # cancelled for still got its fresh run.
    assert isinstance(errors[0]["exception"], ValueError)
    assert not task.done()
    await stop(task)


async def test_react_latest_each_slow_unwind_does_not_hold_other_keys():
    feed, log = Feed(), []
    unwinding, release = asyncio.Event(), asyncio.Event()

    async def body(rt: Runtime, k: object) -> None:
        key = k
        log.append(("start", key))
        try:
            await asyncio.Event().wait()
        finally:
            if key == "a":
                unwinding.set()
                await release.wait()
            log.append(("end", key))

    task = start(_latest_each(body), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    await until(lambda: log == [("start", "a")])
    feed.fire("a")
    await asyncio.wait_for(unwinding.wait(), 2)
    for key in ("b", "c", "a", "d"):
        feed.fire(key)
    await until(lambda: len(log) == 4)
    # b, c and d started while a's stale run was still unwinding.
    assert log == [("start", "a"), ("start", "b"), ("start", "c"), ("start", "d")]
    release.set()
    await until(lambda: log[-1] == ("start", "a"))
    assert log[-2:] == [("end", "a"), ("start", "a")]
    await stop(task)


async def test_react_latest_each_cancel_during_an_unwind_drains_the_stale_run():
    feed, log = Feed(), []
    unwinding, release = asyncio.Event(), asyncio.Event()

    async def body(rt: Runtime, k: object) -> None:
        log.append("start")
        try:
            await asyncio.Event().wait()
        finally:
            unwinding.set()
            await release.wait()
            log.append("end")

    task = start(_latest_each(body), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    await until(lambda: log == ["start"])
    feed.fire("a")
    await asyncio.wait_for(unwinding.wait(), 2)
    task.cancel()
    await settle_loop()
    assert not task.done()  # still waiting on the stale run's unwind
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 2)
    # The stale run unwound fully and no fresh run began.
    assert log == ["start", "end"]
    assert feed.closed


# ---------------------------------------------------------------------------
# initial: subscribe, then read, then follow
# ---------------------------------------------------------------------------


def _keys(log: list, keys: object) -> Read:
    async def read(rt: Runtime) -> object:
        log.append("read")
        return keys

    return Read(read)


async def test_react_latest_each_initial_starts_a_run_per_key_after_subscribing():
    log: list = []
    feed = Feed(log)

    async def body(rt: Runtime, k: object) -> None:
        log.append(("start", k))
        await asyncio.Event().wait()

    task = start(
        ReactLatestEach(FEED, lambda k: Body(body, k), initial=_keys(log, ["a", "b", "a"])),
        feed=feed,
    )
    await until(lambda: len(log) == 4)
    # Bound before the read; a repeat in the read is one run.
    assert log == ["bind", "read", ("start", "a"), ("start", "b")]
    feed.fire("c")
    await until(lambda: ("start", "c") in log)
    await stop(task)


async def test_react_latest_each_initial_takes_a_literal_list():
    feed, seen = Feed(), []

    async def body(rt: Runtime, k: object) -> None:
        seen.append(k)

    task = start(ReactLatestEach(FEED, lambda k: Body(body, k), initial=["x", "y"]), feed=feed)
    await until(lambda: sorted(seen) == ["x", "y"])
    await stop(task)


async def test_react_latest_each_initial_keeps_a_change_landing_during_the_read():
    feed, log = Feed(), []
    reading, release = asyncio.Event(), asyncio.Event()

    async def read(rt: Runtime) -> object:
        reading.set()
        await release.wait()
        return ["a"]

    async def body(rt: Runtime, k: object) -> None:
        log.append(("start", k))
        await asyncio.Event().wait()

    task = start(ReactLatestEach(FEED, lambda k: Body(body, k), initial=Read(read)), feed=feed)
    await asyncio.wait_for(reading.wait(), 2)
    feed.fire("b")  # lands after subscribing, before the read answers
    release.set()
    await until(lambda: ("start", "b") in log)
    assert log[0] == ("start", "a")
    await stop(task)


async def test_react_latest_each_initial_repeat_after_a_quick_finish_is_one_run():
    feed, runs = Feed(), []

    async def keys():
        yield "a"
        await asyncio.sleep(0.01)  # a's run finishes before the repeat
        yield "a"

    async def read(rt: Runtime) -> object:
        return keys()

    async def body(rt: Runtime, k: object) -> None:
        runs.append(k)

    task = start(ReactLatestEach(FEED, lambda k: Body(body, k), initial=Read(read)), feed=feed)
    await until(lambda: runs == ["a"])
    await asyncio.sleep(0.03)
    assert runs == ["a"]
    await stop(task)


async def test_react_latest_each_initial_read_error_ends_the_flow_and_closes():
    feed = Feed()

    async def read(rt: Runtime) -> object:
        raise ValueError("read")

    task = start(
        ReactLatestEach(FEED, lambda k: Body(_parked([]), k), initial=Read(read)), feed=feed
    )
    with pytest.raises(ValueError, match="read"):
        await asyncio.wait_for(task, 2)
    assert feed.receivers == []
    assert feed.closed


@pytest.mark.parametrize("where", ["initial", "notified"])
async def test_react_latest_each_unhashable_key_ends_the_flow(where: str):
    feed, log = Feed(), []
    initial = [["x"]] if where == "initial" else []
    task = start(ReactLatestEach(FEED, lambda k: Body(_parked(log), k), initial=initial), feed=feed)
    if where == "notified":
        await until(lambda: feed.receivers)
        feed.fire(["x"])
    with pytest.raises(TypeError, match="ReactLatestEach"):
        await asyncio.wait_for(task, 2)
    assert log == []
    assert feed.closed


async def test_react_latest_each_cancel_drains_every_run_and_unbinds():
    feed, log = Feed(), []
    task = start(_latest_each(_parked(log)), feed=feed)
    await until(lambda: feed.receivers)
    feed.fire("a")
    feed.fire("b")
    await until(lambda: len(log) == 2)
    await stop(task)
    assert sorted(log) == [("end", "a"), ("end", "b"), ("start", "a"), ("start", "b")]
    assert feed.receivers == []
    assert feed.closed
