"""The cluster pool on a real Ray (tier A): a carrier it records ended has no actor left.

The pool can come to record a carrier's end without having seen its actor
die: a stop or the close running out of time behind a slower stop, or the
actor's calls failing while it lives. Ray is asked each time, by the
carrier's handle, whether the actor is really gone. A caller that only waits
on a carrier someone else is stopping never ends it for them.
"""

from __future__ import annotations

import asyncio

import pytest
from _support.pool_bodies import Spin, cooperative
from _support.pool_cases.case_cluster import DropConnections, SlowExit, ensure_ray

import nu
from nustd.pool.pools.cluster import ActorPool, CarrierGone


pytestmark = [pytest.mark.ray, pytest.mark.timeout(180)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


async def gone(handle: object, timeout: float = 15.0) -> bool:
    """Whether Ray has no actor for ``handle``, asked until ``timeout``."""
    deadline = asyncio.get_running_loop().time() + timeout
    while ActorPool.probe(handle).state != "ended":  # type: ignore[arg-type]
        if asyncio.get_running_loop().time() > deadline:
            return False
        await asyncio.sleep(0.2)
    return True


async def slow_stop(name: str) -> tuple[ActorPool, object, asyncio.Task]:
    """A pool with one carrier whose stop (8 s of grace) is held up by a sync body."""
    pool = ActorPool(name=name, grace=0.3)
    await pool.asetup(None)  # type: ignore[arg-type]
    w = await pool.alaunch()
    await pool.adispatch(Spin(60), w)
    await asyncio.sleep(0.5)  # spinning: a stop arriving first would end it before it starts
    first = asyncio.create_task(pool.astop(w, 8.0))
    await asyncio.sleep(0.5)
    return pool, w, first


async def test_a_shorter_stop_during_a_slow_stop_leaves_no_actor():
    pool, w, first = await slow_stop("ends-stop")
    try:
        second = await pool.astop(w, 0.2)
        assert (second.state, second.cause) == ("ended", "killed")  # it forced the end
        assert (await first).state == "ended"
        assert await gone(w)
    finally:
        ActorPool.reap(w)  # type: ignore[arg-type]
        await pool.acleanup()


async def test_the_close_during_a_slow_stop_leaves_no_actor():
    pool, w, first = await slow_stop("ends-close")
    try:
        await pool.acleanup()
        assert pool.status(w).state == "ended"
        assert (await first).state == "ended"
        assert await gone(w)
    finally:
        ActorPool.reap(w)  # type: ignore[arg-type]


async def test_a_teleport_leaving_a_stopping_carrier_lets_the_stop_finish(tmp_path):
    torn = tmp_path / "torn"
    ctx = nu.Provide(SlowExit, kwargs={"path": str(torn), "seconds": 3.0})
    pool = ActorPool(name="ends-teleport", grace=0.5, ctx=ctx)
    await pool.asetup(None)  # type: ignore[arg-type]
    w = await pool.alaunch()
    teleport = asyncio.create_task(pool.ateleport(cooperative(), w))
    await asyncio.sleep(0.5)
    try:
        stopped = await pool.astop(w, 10.0)
        with pytest.raises(CarrierGone):
            await teleport
        assert (stopped.state, stopped.cause) == ("ended", "stopped")
        assert torn.read_text() == "torn down"
        assert await gone(w)
    finally:
        ActorPool.reap(w)  # type: ignore[arg-type]
        await pool.acleanup()


async def test_an_actor_lost_to_a_network_blip_is_ended_not_left_running():
    pool = ActorPool(name="ends-blip", grace=2.0)
    await pool.asetup(None)  # type: ignore[arg-type]
    w = await pool.alaunch()
    try:
        await pool.ateleport(DropConnections(1.0), w)
        run = await pool.adispatch(cooperative(), w)
        ran = await pool.await_exit(run, 30)
        carrier = await pool.await_exit(w, 30)
        assert (ran.state, ran.exit) == ("ended", "lost")
        assert (carrier.state, carrier.cause) == ("ended", "crashed")
        assert await gone(w)  # the pool still holds its handle: nothing else ends it
    finally:
        ActorPool.reap(w)  # type: ignore[arg-type]
        await pool.acleanup()


@pytest.mark.parametrize(
    ("verb", "grace"), [("kill", 0.0), ("kill", 1.0), ("stop", 0.0), ("stop", 1.0)]
)
async def test_a_carrier_whose_kill_has_not_landed_is_not_recorded_ended(monkeypatch, verb, grace):
    # Ray takes the kill but it lands late (its GCS down, or slow): the pool
    # must not record the carrier ended while its actor lives, at grace 0 or
    # once the grace is spent. It records the end once Ray says it is gone.
    import ray

    real = ray.kill
    loop = asyncio.get_running_loop()
    monkeypatch.setattr(
        ray, "kill", lambda actor, **kw: loop.call_later(3.0, lambda: real(actor, **kw))
    )
    pool = ActorPool(name=f"ends-late-{verb}-{int(grace)}", grace=grace)
    await pool.asetup(None)  # type: ignore[arg-type]
    w = await pool.alaunch()
    try:
        await pool.adispatch(Spin(60), w)
        await asyncio.sleep(0.5)
        if verb == "kill":
            await pool.akill(w)
        else:
            await pool.astop(w)
        st = pool.status(w)
        if st.state == "ended":
            assert ActorPool.probe(w).state == "ended", f"{verb}: recorded ended, its actor lives"
        st = await pool.await_exit(w, 15)
        assert st.state == "ended"
        assert st.cause == "killed"
        assert await gone(w)
    finally:
        monkeypatch.setattr(ray, "kill", real)
        ActorPool.reap(w)  # type: ignore[arg-type]
        await pool.acleanup()
