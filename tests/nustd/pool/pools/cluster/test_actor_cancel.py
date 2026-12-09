"""The actor half of a cluster carrier without Ray: a cancel is never lost to ordering.

Ray does not promise that two calls to an async actor start in the order
they were sent, and the pool sends a cancel as soon as it is asked. So the
actor itself keeps the promise: a cancel that arrives before its run is
opened, or before the run's first step, still ends that run ``cancelled``
and its body never runs. The plain class is driven here directly, on a bare
Context, its terms sent as wire bytes as the pool sends them, so these run
anywhere.
"""

from __future__ import annotations

import asyncio

from _support.pool_bodies import AGuarded, Mark

import nu
from nu.lang import wire
from nu.lang.runtime import Context
from nustd.pool.pools.cluster.fabric._actor import _Actor


def _actor() -> _Actor:
    actor = _Actor()
    actor._ctx = Context()
    return actor


def _late_mark(path) -> nu.Nu:
    return nu.Sequential(nu.Delay(0.3), Mark(str(path), "ran"))


async def test_a_cancel_before_its_dispatch_ends_the_run_without_a_step(tmp_path):
    actor, ran = _actor(), tmp_path / "ran"
    await actor.cancel(1)
    assert await actor.dispatch(1, wire.dumps(_late_mark(ran))) == "ack"
    assert await actor.join(1) == ("cancelled", None)
    await asyncio.sleep(0.5)
    assert not ran.exists()


async def test_a_cancel_before_its_execute_ends_the_teleport_cancelled(tmp_path):
    actor, ran = _actor(), tmp_path / "ran"
    await actor.cancel(2)
    assert await actor.execute(2, wire.dumps(_late_mark(ran))) == ("cancelled", None)
    await asyncio.sleep(0.5)
    assert not ran.exists()


async def test_a_cancel_before_the_first_step_ends_the_run_without_one(tmp_path):
    actor, ran = _actor(), tmp_path / "ran"
    assert await actor.dispatch(3, wire.dumps(_late_mark(ran))) == "ack"  # opened, no step yet
    await actor.cancel(3)
    assert await actor.join(3) == ("cancelled", None)
    await asyncio.sleep(0.5)
    assert not ran.exists()


async def test_a_cancel_mid_body_raises_at_its_next_await(tmp_path):
    actor, fin = _actor(), tmp_path / "finally"
    await actor.dispatch(4, wire.dumps(AGuarded(str(fin), 60)))
    await asyncio.sleep(0.2)
    await actor.cancel(4)
    assert await actor.join(4) == ("cancelled", None)
    assert fin.read_text() == "finally ran"


async def test_a_stale_cancel_costs_nothing_and_leaves_later_runs_alone():
    actor = _actor()
    assert await actor.execute(5, wire.dumps(nu.Add(1, 1))) == ("ok", 2)
    await actor.cancel(5)  # ended already: kept as an early cancel, never matched
    assert await actor.execute(6, wire.dumps(nu.Add(2, 2))) == ("ok", 4)
