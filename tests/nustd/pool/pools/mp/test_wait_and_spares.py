"""``Wait`` and the ``spares=`` knob. Real processes, no mocks, spawns kept few."""

from __future__ import annotations

import asyncio
import os
import signal
import time

import pytest
from _support.pool_carriers import HoldAfterHangup, Marker, carrier_handle

import nu
from nustd.pool import Kill, Launch, Status, Wait
from nustd.pool.pools import mp
from nustd.pool.pools.mp import (
    CarrierGone,
    CarrierStatus,
    ProcessPool,
    ProcessPoolRef,
    UnknownHandle,
)
from nustd.pool.pools.mp import pool as pool_preset


MP = ProcessPoolRef()


pytestmark = pytest.mark.slow


class Local(nu.Shape):
    """The carrier a tree launched, held for the rest of the tree."""

    w = nu.mem.IntRef.slot()


@pytest.fixture
def pool():
    p = ProcessPool(name="nu-test-wait")
    p.setup(None)
    try:
        yield p
    finally:
        p.cleanup()


@pytest.fixture
def ctx(pool):
    return nu.Context().bind(ProcessPool, pool)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


async def _until(fn, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if fn():
            return True
        await asyncio.sleep(0.01)
    return False


def _sync_until(fn, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if fn():
            return True
        time.sleep(0.01)
    return False


# --- Wait -------------------------------------------------------------------


async def test_wait_on_a_killed_carrier_returns_its_record_at_once(ctx, pool):
    num = pool.launch()
    pool.kill(num)
    value, _ = await asyncio.wait_for(nu.arun(Wait(MP, target=nu.Literal(num)), ctx), 1.0)
    assert isinstance(value, CarrierStatus)
    assert (value.state, value.exitcode, value.cause) == ("ended", -9, "killed")
    # The sync path answers the same, without blocking.
    assert nu.run(mp.Pool().wait(nu.Literal(num)), ctx)[0] == value


async def test_wait_on_an_unknown_id_raises(ctx, pool):
    with pytest.raises(UnknownHandle):
        await nu.arun(Wait(MP, target=nu.Literal(carrier_handle(pool, 999))), ctx)
    with pytest.raises(UnknownHandle):
        pool.wait(carrier_handle(pool, 999))


async def test_wait_completes_when_another_branch_kills_the_carrier(ctx, pool):
    num = pool.launch()
    statuses: list = []

    # The waiting arm reports through a host-side list, read once the
    # Gather is over.
    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(status: object) -> None:
        statuses.append(status)

    tree = nu.Gather(
        keep(Wait(MP, target=nu.Literal(num))),
        nu.DelayedDo(0.2, Kill(MP, target=nu.Literal(num))),
    )
    start = time.monotonic()
    await asyncio.wait_for(nu.arun(tree, ctx), 5.0)
    assert time.monotonic() - start >= 0.2
    assert [(s.exitcode, s.cause) for s in statuses] == [(-signal.SIGKILL, "killed")]


async def test_wait_sees_a_carrier_that_exits_on_its_own(ctx, pool):
    """No pool verb at all: the child leaves on a raw stop frame and Wait reads its code."""
    tree = nu.mem.let(Local, Wait(MP, target=Local.w), w=Launch(MP))
    task = asyncio.ensure_future(nu.arun(tree, ctx))
    assert await _until(
        lambda: pool.carriers() and pool.status(pool.carriers()[0]).state == "running"
    )
    handle = pool._carriers[pool.carriers()[0]["num"]]
    await asyncio.sleep(0.05)
    assert not task.done()
    handle.conn.send(("stop",))
    value, _ = await asyncio.wait_for(task, 5.0)
    assert (value.exitcode, value.cause) == (0, "stopped")


async def test_a_cancelled_wait_leaves_no_waiter_behind(ctx, pool):
    num = pool.launch()
    task = asyncio.ensure_future(nu.arun(Wait(MP, target=nu.Literal(num)), ctx))
    handle = pool._carriers[num["num"]]
    assert await _until(lambda: bool(handle._exit_waiters))
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert handle._exit_waiters == []
    assert pool.status(num).state == "running"


async def test_wait_with_a_timeout_returns_the_status_as_it_stands(ctx, pool):
    num = pool.launch()
    start = time.monotonic()
    status = pool.wait(num, timeout=0.2)
    assert 0.2 <= time.monotonic() - start < 0.6
    assert status.state == "running"

    start = time.monotonic()
    value, _ = await nu.arun(Wait(MP, target=nu.Literal(num), timeout=0.2), ctx)
    assert 0.2 <= time.monotonic() - start < 0.6
    assert value.state == "running"


async def test_wait_with_a_timeout_returns_when_the_pipe_closed_but_the_process_lingers():
    """The carrier hangs up its pipe and holds on: requests fail by ``grace``, Wait is still bounded.

    The pool waits up to ``grace`` for the exit before failing a request, so
    the error carries a cause; a carrier that hung up and stays is ``crashed``.
    """
    pool = ProcessPool(name="nu-test-wait-linger", grace=1.0)
    pool.setup(None)  # type: ignore[arg-type]
    try:
        await _lingers(pool)
    finally:
        await pool.acleanup()


async def _lingers(pool: ProcessPool) -> None:
    num = pool.launch()
    pid = pool.status(num).handle["pid"]
    start = time.monotonic()
    with pytest.raises(CarrierGone) as gone:
        await asyncio.wait_for(pool.ateleport(HoldAfterHangup(600), num), 5.0)
    assert time.monotonic() - start < 3.0
    assert gone.value.cause == "crashed"
    assert _pid_alive(pid)

    start = time.monotonic()
    status = await pool.await_exit(num, timeout=0.3)
    assert 0.3 <= time.monotonic() - start < 0.8
    assert status.state != "ended"
    assert pool.wait(num, timeout=0.1).state != "ended"

    await pool.akill(num)
    status = pool.status(num)
    assert (status.state, status.exitcode, status.cause) == ("ended", -9, "killed")


# --- spares -----------------------------------------------------------------


def test_spares_fill_launch_takes_one_and_the_shelf_refills():
    pool = ProcessPool(name="nu-test-spares", spares=2)
    pool.setup(None)  # type: ignore[arg-type]
    try:
        # Warming spares are registered but never listed.
        assert _sync_until(lambda: len(pool._carriers) == 2)
        assert pool.carriers() == []
        assert _sync_until(lambda: len(pool._shelf) == 2)
        shelf = list(pool._shelf)
        assert pool.carriers() == []  # spares are not handed out yet

        start = time.monotonic()
        taken = pool.launch()
        assert time.monotonic() - start < 0.1  # a list pop, not a spawn
        assert taken["num"] == shelf[0]
        assert pool.carriers() == [taken]
        assert pool.teleport(nu.Add(1, 1), taken) == 2

        # The take started a refill; it stays unlisted while it warms up.
        assert _sync_until(lambda: len(pool._carriers) == 3)
        assert pool.carriers() == [taken]
        assert _sync_until(lambda: len(pool._shelf) == 2)
        assert taken not in pool._shelf

        # A ctx of its own is never a spare.
        cold = pool.launch(nu.Provide(Marker, kwargs={}))
        assert cold not in shelf and cold not in pool._shelf
        pids = [
            pool.status(w).handle["pid"]
            for w in [*pool.carriers(), *(carrier_handle(pool, s) for s in pool._shelf)]
        ]
    finally:
        pool.cleanup()
    assert pool._shelf == []
    assert pool.carriers() == []
    assert not any(_pid_alive(pid) for pid in pids)


async def test_a_spare_that_died_on_the_shelf_is_never_handed_out():
    pool = ProcessPool(name="nu-test-spares-dead", spares=1)
    await pool.asetup(None)  # type: ignore[arg-type]
    try:
        assert await _until(lambda: len(pool._shelf) == 1)
        dead = carrier_handle(pool, pool._shelf[0])
        os.kill(pool.status(dead).handle["pid"], signal.SIGKILL)
        assert (await pool.await_exit(dead, timeout=5.0)).exitcode == -signal.SIGKILL
        assert await _until(lambda: dead["num"] not in pool._shelf)
        taken = await pool.alaunch()
        assert taken["num"] != dead["num"]
        assert pool.status(taken).state == "running"
        assert dead["num"] not in [w["num"] for w in pool.carriers()]
    finally:
        await pool.acleanup()


async def test_spares_in_a_tree_through_the_preset_leave_nothing_behind():
    ref = mp.Pool()
    tree = pool_preset(
        name="nu-test-spares-tree",
        spares=1,
        body=nu.mem.let(Local, Status(MP, target=Local.w), w=ref.launch()),
    )
    status, _ = await nu.arun(tree)
    assert status.state == "running"
    assert not _pid_alive(status.handle["pid"])


def test_spares_in_a_sync_tree():
    ref = mp.Pool()
    tree = pool_preset(
        name="nu-test-spares-sync",
        spares=1,
        body=nu.mem.let(Local, Status(MP, target=Local.w), w=ref.launch()),
    )
    status, _ = nu.run(tree)
    assert status.state == "running"
    assert not _pid_alive(status.handle["pid"])


async def test_closing_mid_refill_leaves_no_carrier():
    """The close lands while every spare is still coming up: none of them survives it."""
    pids: list[int] = []

    class _Spy(ProcessPool):
        def _spawn(self, num, bracket):
            handle = super()._spawn(num, bracket)
            pids.append(handle.pid)
            return handle

    pool = _Spy(name="nu-test-early", spares=3, grace=2.0)
    await pool.asetup(None)  # type: ignore[arg-type]
    await asyncio.sleep(0.05)
    start = time.monotonic()
    await pool.acleanup()
    assert time.monotonic() - start < 2.3
    # Refill threads past the close refuse to spawn; the rest were stopped.
    assert await _until(lambda: pool._filling == 0)
    assert pool._shelf == [] and pool.carriers() == []
    assert all(not _pid_alive(pid) for pid in pids)
