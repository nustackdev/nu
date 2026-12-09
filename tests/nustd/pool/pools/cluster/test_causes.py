"""The cluster pool's causes and errors read as mp's do (tier A, ``NU_TEST_RAY=local``).

Where a carrier's end could be read two ways, the cluster pool reads it as
the process pool does: a stop that had to cut its carrier short is
``killed``, a stop of a carrier still coming up is ``stopped``, a launch the
close caught hands back its ended handle, and a body that calls ``sys.exit`` takes
its carrier (``crashed``), never the driver. Driven on the fabric directly,
so the verbs can race a carrier coming up.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import cooperative, ok_body
from _support.pool_carriers import ASlowTouch, Deaf, Exits, Interrupts, SlowInit
from _support.pool_cases.case_cluster import ensure_ray

import nu
from nu.lang.runtime import Context
from nustd.pool import carrier_of
from nustd.pool.pools.cluster import ActorPool, Cancelled, CarrierGone


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable


pytestmark = [pytest.mark.ray, pytest.mark.timeout(180)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


@pytest.fixture
async def make() -> AsyncIterator[Callable[..., Awaitable[ActorPool]]]:
    """Open cluster pools on this loop; each is closed after the test."""
    opened: list[ActorPool] = []

    async def open_one(**knobs: object) -> ActorPool:
        pool = ActorPool(name="causes", **{"grace": 2.0, **knobs})  # type: ignore[arg-type]
        await pool.asetup(Context())
        opened.append(pool)
        return pool

    yield open_one
    for pool in opened:
        await pool.acleanup()


def slow_init(seconds: float = 3.0) -> nu.Provide:
    return nu.Provide(SlowInit, kwargs={"seconds": seconds})


# --- a carrier still coming up --------------------------------------------------------


async def test_a_stop_of_a_carrier_still_coming_up_reads_stopped(make):
    pool = await make(limit=1, ctx=slow_init())
    first = await pool.adispatch(cooperative())
    queued = await pool.adispatch(ok_body())
    await pool.astop(first, 2.0)  # frees the slot: the queued run's carrier comes up
    await asyncio.sleep(0.5)
    carrier = carrier_of(queued)
    assert pool.status(carrier).state == "pending"
    status = await pool.astop(carrier, 2.0)
    assert (status.state, status.cause) == ("ended", "stopped")
    run = pool.status(queued)
    assert (run.state, run.exit) == ("ended", "revoked")


async def test_a_launch_whose_carrier_is_stopped_as_it_comes_up_says_stopped(make):
    pool = await make(ctx=slow_init())
    launch = asyncio.ensure_future(pool.alaunch())
    await asyncio.sleep(0.5)
    (w,) = pool._carriers.live()
    status = await pool.astop(w.handle.copy(), 2.0)
    assert (status.state, status.cause) == ("ended", "stopped")
    with pytest.raises(CarrierGone) as caught:
        await launch
    assert caught.value.cause == "stopped"


async def test_a_launch_caught_by_the_close_returns_its_ended_handle(make):
    """As on mp and threads: the close ends the carrier, and launch hands back its handle."""
    pool = await make(ctx=slow_init())
    launch = asyncio.ensure_future(pool.alaunch())
    await asyncio.sleep(0.5)
    (w,) = pool._carriers.live()
    await pool.acleanup()
    handle = await launch
    assert handle == w.handle
    assert (w.state, w.cause) == ("ended", "stopped")


# --- a body that exits -----------------------------------------------------------------


async def test_a_teleported_body_that_exits_takes_its_carrier_not_the_driver(make):
    pool = await make()
    w = await pool.alaunch()
    with pytest.raises(CarrierGone) as caught:
        await pool.ateleport(Exits(3), w)
    assert caught.value.cause == "crashed"
    status = await pool.await_exit(w, 10)
    assert (status.state, status.cause) == ("ended", "crashed")


async def test_a_dispatched_body_that_exits_ends_its_run_lost(make):
    pool = await make()
    w = await pool.alaunch()
    run = await pool.await_exit(await pool.adispatch(Exits(3), w), 10)
    assert (run.state, run.exit) == ("ended", "lost")
    carrier = await pool.await_exit(w, 10)
    assert (carrier.state, carrier.cause) == ("ended", "crashed")


async def test_a_body_that_raises_keyboard_interrupt_ends_failed_not_in_the_driver(make):
    """As a process carrier reads a body its SIGINT ended: failed with ``Cancelled``, nobody asked.

    A cancel, not a body error: nothing lands on the carrier's errors.
    """
    pool = await make()
    w = await pool.alaunch()
    with pytest.raises(Cancelled):
        await pool.ateleport(Interrupts(), w)
    run = await pool.await_exit(await pool.adispatch(Interrupts(), w), 10)
    assert (run.state, run.exit) == ("ended", "failed")
    assert isinstance(run.error, Cancelled), run
    assert str(run.error) == f"run {run.id} ended cancelled, nobody asked", run
    carrier = pool.status(w)
    assert carrier.state == "running"
    assert carrier.errors == (), carrier


# --- a stop that had to cut its carrier short ------------------------------------------


async def test_a_stop_that_cut_a_body_deaf_to_cancel_reads_killed(make):
    pool = await make()
    w = await pool.alaunch()
    run = await pool.adispatch(Deaf(60), w)
    await asyncio.sleep(0.3)
    status = await pool.astop(w, 1.0)
    assert (status.state, status.cause) == ("ended", "killed")
    ended = pool.status(run)
    assert (ended.state, ended.exit) == ("ended", "stopped")


async def test_a_close_that_cut_slow_teardowns_reads_killed_for_every_carrier(make, tmp_path):
    """The actor's own deadline and the driver's wait end together: one answer, every carrier."""
    pool = await make(grace=1.0)
    carriers = [
        await pool.alaunch(
            nu.Provide(
                ASlowTouch, kwargs={"path": str(tmp_path / f"t{n}"), "seconds": 0.8 + 0.01 * n}
            )
        )
        for n in range(8)
    ]
    await pool.acleanup()
    causes = [pool.status(w).cause for w in carriers]
    assert causes == ["killed"] * 8


async def test_a_stop_whose_teardown_finished_in_time_reads_stopped(make, tmp_path):
    pool = await make()
    w = await pool.alaunch(
        nu.Provide(ASlowTouch, kwargs={"path": str(tmp_path / "t"), "seconds": 0.3})
    )
    status = await pool.astop(w, 2.0)
    assert (status.state, status.cause) == ("ended", "stopped")
    assert (tmp_path / "t").read_text() == "torn down"
