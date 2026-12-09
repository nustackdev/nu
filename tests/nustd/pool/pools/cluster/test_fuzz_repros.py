"""Holes the cluster pool fuzzer (``fuzz_cluster.py``) found, as deterministic repros.

Each is ``xfail(strict=True)`` named after its hole, until a fix lands: a
fix makes it pass, and strict xfail then fails the suite so the mark comes
off with the fix.
"""

from __future__ import annotations

import asyncio

import pytest
from _support.pool_bodies import Spin
from _support.pool_cases.case_cluster import ensure_ray

import nu
from nu.lang.runtime import Context
from nustd.pool.pools.cluster import ActorPool


pytestmark = [pytest.mark.ray, pytest.mark.timeout(120)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


@pytest.mark.xfail(
    strict=True,
    reason="N1: a cut teleport is booked ended and its held carrier idle while its body still runs",
)
async def test_n1_a_cut_teleport_keeps_its_carrier_busy_until_its_body_ends():
    # The caller gives up on a teleport whose body holds the actor's loop in
    # sync code. The body runs on (no cancel reaches it), so the carrier is
    # not free: the next dispatch to it must wait its turn, as on mp, not go
    # out at once and fail with no ack.
    pool = ActorPool(name="n1", grace=1.0, ack_timeout=1.0, num_cpus=0.01)
    await pool.asetup(Context())
    try:
        w = await pool.alaunch()
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(pool.ateleport(Spin(4.0), w), 0.5)
        busy = pool.status(w).run
        run = await pool.adispatch(nu.Delay(0.01), w)  # raises TimeoutError: no ack in 1s
        assert busy is not None
        assert (await pool.await_exit(run, 10)).exit == "ok"
    finally:
        await pool.acleanup()
