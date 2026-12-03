"""``TaskSignal``: nearest wins, thread and loop wakeups, and the in-body ops."""

from __future__ import annotations

import asyncio
import threading
import time

import nu
from nustd.executor import TaskSignal, bind_signal, ops, signal_of


def test_unset_until_set_and_set_once():
    sig = TaskSignal()
    assert not sig.is_set() and sig.asked_at is None
    assert sig.set() is True
    assert sig.is_set() and sig.asked_at is not None
    first = sig.asked_at
    assert sig.set() is False
    assert sig.asked_at == first


def test_the_nearest_bound_signal_wins():
    outer, inner = TaskSignal(), TaskSignal()
    ctx = bind_signal(nu.Context(), outer)
    nested = bind_signal(ctx, inner)
    assert signal_of(nu.Context()) is None
    assert signal_of(ctx) is outer
    assert signal_of(nested) is inner
    outer.set()
    assert nu.run(ops.interrupted(), nested)[0] is False
    assert nu.run(ops.interrupted(), ctx)[0] is True


def test_a_thread_waiter_wakes():
    sig = TaskSignal()
    threading.Timer(0.05, sig.set).start()
    start = time.monotonic()
    assert sig.wait(5)
    assert time.monotonic() - start < 2


async def test_a_loop_waiter_wakes_from_another_thread():
    sig = TaskSignal()
    threading.Timer(0.05, sig.set).start()
    await asyncio.wait_for(sig.await_(), 5)
    assert sig.is_set()


async def test_until_interrupted_returns_once_set():
    sig = TaskSignal()
    ctx = bind_signal(nu.Context(), sig)
    loop = asyncio.get_running_loop()
    loop.call_later(0.05, sig.set)
    await asyncio.wait_for(nu.arun(ops.until_interrupted(), ctx), 5)


def test_until_interrupted_blocks_the_sync_runner_until_set():
    sig = TaskSignal()
    ctx = bind_signal(nu.Context(), sig)
    threading.Timer(0.05, sig.set).start()
    nu.run(ops.until_interrupted(), ctx)
    assert sig.is_set()


async def test_outside_any_task_until_interrupted_never_returns():
    raced = nu.Race(ops.until_interrupted(), nu.Delay(0.1))
    await asyncio.wait_for(nu.arun(raced), 5)  # the Delay wins
    assert (await nu.arun(ops.interrupted()))[0] is False
