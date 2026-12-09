"""Holes the cluster pool fuzzer (``fuzz_cluster.py``) found, as deterministic repros.

Each is named after its hole. One still open is ``xfail(strict=True)``
until its fix lands; the mark comes off with the fix.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

import pytest
from _support.cluster_fuzz_bodies import Ev
from _support.pool_bodies import Spin
from _support.pool_carriers import Deaf
from _support.pool_cases.case_cluster import ensure_ray

import nu
from nu.lang.runtime import Context
from nustd.pool.pools.cluster import ActorPool


if TYPE_CHECKING:
    from pathlib import Path


pytestmark = [pytest.mark.ray, pytest.mark.timeout(120)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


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


def _times(path: Path, event: str) -> list[float]:
    if not path.exists():
        return []
    return [
        float(line.split()[2]) for line in path.read_text().splitlines() if line.startswith(event)
    ]


def _deaf(path: Path, seconds: float) -> object:
    """A body deaf to its cancel, the loop free: it marks its enter and its leave."""
    return nu.Sequential(Ev(str(path), "enter"), Deaf(seconds), Ev(str(path), "leave"))


async def test_n1_a_cut_teleport_deaf_to_its_cancel_never_shares_its_carrier(tmp_path):
    # The body swallows the cancel and runs on with the loop free: the next
    # run on the carrier must start after it left, never beside it.
    pool = ActorPool(name="n1d", grace=5.0, num_cpus=0.01)
    await pool.asetup(Context())
    first, second = tmp_path / "first", tmp_path / "second"
    try:
        w = await pool.alaunch()
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(pool.ateleport(_deaf(first, 2.0), w), 1.0)
        assert pool.status(w).run is not None
        run = await pool.adispatch(nu.Sequential(Ev(str(second), "enter")), w)
        assert (await pool.await_exit(run, 15)).exit == "ok"
        assert _times(second, "enter")[0] >= _times(first, "leave")[0]
    finally:
        await pool.acleanup()


async def test_n1_a_dispatch_cut_with_its_ack_in_flight_keeps_its_carrier_busy(tmp_path):
    # The caller is cut after the actor opened the body and acked, before the
    # ack is read here (the driver's loop held). The body is deaf to the
    # cancel sent for it: its run stays live and its carrier busy until it ends.
    pool = ActorPool(name="n1s", grace=5.0, num_cpus=0.01)
    await pool.asetup(Context())
    first, second = tmp_path / "first", tmp_path / "second"
    try:
        w = await pool.alaunch()
        cut = asyncio.ensure_future(pool.adispatch(_deaf(first, 2.0), w))
        await asyncio.sleep(0)  # the dispatch call goes out
        time.sleep(0.5)  # hold the loop: the ack arrives, unread
        cut.cancel()
        with pytest.raises(asyncio.CancelledError):
            await cut
        assert _times(first, "enter"), "the body never started: no cut in flight"
        assert pool.status(w).run is not None
        run = await pool.adispatch(nu.Sequential(Ev(str(second), "enter")), w)
        assert (await pool.await_exit(run, 15)).exit == "ok"
        assert _times(second, "enter")[0] >= _times(first, "leave")[0]
    finally:
        await pool.acleanup()
