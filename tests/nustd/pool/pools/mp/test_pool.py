"""Resource-level tests for ``nustd.pool.pools.mp.ProcessPool``. Real processes, no mocks."""

from __future__ import annotations

import asyncio
import os
import threading
import time

import pytest
from _support.pool_carriers import RESIDENT, Block, LingerAfterSend, Marker, carrier_handle

import nu
from nustd.pool import RunHandle
from nustd.pool.pools.mp import (
    CarrierGone,
    CarrierStatus,
    ProcessPool,
    UnknownHandle,
    Unsupported,
)


pytestmark = pytest.mark.slow


# --- helpers ----------------------------------------------------------------


def _pid_of(pool: ProcessPool, num: int) -> int:
    return pool.status(num).handle["pid"]


def _alive(pool: ProcessPool, num: int) -> bool:
    return pool.status(num).state != "ended"


def _running(pool: ProcessPool, num: int) -> bool:
    return pool.status(num).run is not None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def _wait_gone(pid: int, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def pool():
    p = ProcessPool(name="nu-test")
    p.setup(None)
    try:
        yield p
    finally:
        p.cleanup()


# --- launch -----------------------------------------------------------------


def test_launch_returns_usable_ids(pool):
    a = pool.launch()
    b = pool.launch()
    assert a != b
    assert pool.carriers() == [a, b]
    assert _alive(pool, a) and _alive(pool, b)
    assert pool.teleport(nu.Add(1, 2), a) == 3
    assert pool.teleport(nu.Add(10, 20), b) == 30


def test_ids_are_monotonic_and_never_reused(pool):
    first = pool.launch()
    pool.kill(first)
    second = pool.launch()
    third = pool.launch()
    assert second["num"] > first["num"]
    assert third["num"] > second["num"]
    assert first not in pool.carriers()
    assert _alive(pool, first) is False
    assert pool.status(first).cause == "killed"


def test_launch_ships_the_ctx_bracket(pool):
    plain = pool.launch()
    marked = pool.launch(nu.Provide(Marker, kwargs={"label": "hi"}))
    assert pool.teleport(nu.context.FabricRef(Marker).exists(), plain) is False
    assert pool.teleport(nu.context.FabricRef(Marker).exists(), marked) is True


def test_pool_default_ctx_applies_to_every_carrier():
    p = ProcessPool(name="nu-test-ctx", ctx=nu.Provide(Marker, kwargs={"label": "pool"}))
    p.setup(None)
    try:
        w = p.launch()
        assert p.teleport(nu.context.FabricRef(Marker).exists(), w) is True
    finally:
        p.cleanup()


# --- dispatch ---------------------------------------------------------------


def test_dispatch_returns_promptly(pool):
    w = pool.launch()

    start = time.monotonic()
    pool.dispatch(RESIDENT, w)
    elapsed = time.monotonic() - start

    # The body never terminates; if Dispatch awaited it this would hang.
    assert elapsed < 1.0
    assert _running(pool, w) is True


def test_the_ack_goes_out_before_a_body_that_holds_the_loop(pool):
    """A run sent the moment the last one's reply is in is acked before its body gets the loop.

    The carrier may still be inside that reply's send then. A body that
    never yields, started ahead of the ack, would keep the ack from ever
    going out.
    """
    w = pool.launch()
    pool.teleport(LingerAfterSend(0.3), w)  # its own reply is the first frame to linger
    start = time.monotonic()
    pool.dispatch(Block(5), w)
    assert time.monotonic() - start < 2.0
    assert _running(pool, w) is True
    pool.kill(w)


def test_a_teleport_to_a_busy_carrier_waits_for_the_run_on_it(pool):
    w = pool.launch()
    resident = pool.dispatch(RESIDENT, w)
    answers: list = []
    waiter = threading.Thread(target=lambda: answers.append(pool.teleport(nu.Add(2, 2), w)))
    waiter.start()
    assert _poll(lambda: len(pool.status(w).queued) == 1)
    assert pool.status(w).run["run"] == resident["run"]
    assert answers == []
    pool.cancel(resident)
    waiter.join(10)
    assert answers == [4]
    assert pool.status(resident).exit == "cancelled"


def test_teleport_reraises_the_child_error(pool):
    w = pool.launch()
    with pytest.raises(ZeroDivisionError):
        pool.teleport(nu.Div(1, 0), w)


# --- kill -------------------------------------------------------------------


def test_kill_terminates_a_carrier_running_a_resident_body_and_is_prompt(pool):
    w = pool.launch()
    pid = _pid_of(pool, w)
    pool.dispatch(RESIDENT, w)

    start = time.monotonic()
    pool.kill(w)
    elapsed = time.monotonic() - start

    # SIGKILL to the group, reaped by the reader: no ladder, no join.
    assert elapsed < 1.0
    assert pool.status(w).exitcode == -9
    assert _alive(pool, w) is False
    assert _wait_gone(pid)


def test_kill_is_idempotent(pool):
    w = pool.launch()
    pool.kill(w)
    pool.kill(w)
    pool.kill(w)
    pool.kill(carrier_handle(pool, 9999))
    assert pool.carriers() == []


def test_calls_on_a_killed_id_raise_rather_than_hang(pool):
    w = pool.launch()
    pool.kill(w)
    with pytest.raises(CarrierGone) as gone:
        pool.teleport(nu.Add(1, 1), w)
    assert (gone.value.cause, gone.value.exitcode) == ("killed", -9)
    with pytest.raises(UnknownHandle):
        pool.teleport(nu.Add(1, 1), carrier_handle(pool, 9999))


def test_teleport_in_flight_fails_when_the_carrier_is_killed(pool):
    w = pool.launch()
    result: list[object] = []

    def call() -> None:
        try:
            result.append(pool.teleport(nu.DelayedDo(30, nu.Noop()), w))
        except BaseException as exc:
            result.append(exc)

    import threading

    t = threading.Thread(target=call, daemon=True)
    t.start()
    time.sleep(0.2)
    pool.kill(w)
    t.join(timeout=5)
    assert not t.is_alive()
    assert isinstance(result[0], CarrierGone)
    assert result[0].cause == "killed"


# --- teardown ---------------------------------------------------------------


def test_cleanup_reaps_every_carrier():
    p = ProcessPool(name="nu-test-teardown")
    p.setup(None)
    ids = [p.launch() for _ in range(3)]
    pids = [_pid_of(p, w) for w in ids]
    p.dispatch(RESIDENT, ids[0])

    start = time.monotonic()
    p.cleanup()
    assert time.monotonic() - start < 1.0  # all three stop on the frame, in parallel
    assert [p.status(w).exitcode for w in ids] == [0, 0, 0]
    assert p.carriers() == []
    for pid in pids:
        assert _wait_gone(pid)


async def test_acleanup_reaps_under_cancellation():
    """Cleanup survives the enclosing task being cancelled.

    An ``acleanup`` that is ``asyncio.to_thread(self.cleanup)`` abandons the
    cleanup thread when the enclosing task is cancelled, so the tree completes
    with the child still alive. ``ProcessPool.acleanup`` does its work inline with no await points, so a
    cancellation cannot land inside it.
    """
    bracket = nu.Provide(ProcessPool, kwargs={"name": "nu-test-cancel"})
    pids: list[int] = []
    entered = asyncio.Event()

    async def body() -> None:
        ctx = nu.Context()
        async with bracket._aenter(ctx) as inner:
            pool = inner.get(ProcessPool)
            w = await pool.alaunch()
            pids.append(_pid_of(pool, w))
            await pool.adispatch(RESIDENT, w)
            entered.set()
            await asyncio.sleep(60)

    task = asyncio.create_task(body())
    await asyncio.wait_for(entered.wait(), timeout=30)
    assert _pid_alive(pids[0])

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # The await above returned, so teardown has already finished. No polling
    # grace here on purpose: that is exactly the assertion.
    assert not _pid_alive(pids[0])


async def test_async_lifecycle_round_trip():
    bracket = nu.Provide(ProcessPool, kwargs={"name": "nu-test-async"})
    ctx = nu.Context()
    async with bracket._aenter(ctx) as inner:
        pool = inner.get(ProcessPool)
        w = await pool.alaunch()
        assert await pool.ateleport(nu.Add(2, 3), w) == 5
        await pool.akill(w)
        assert _alive(pool, w) is False
        assert (await pool.await_exit(w)).exitcode == -9


# --- reads ------------------------------------------------------------------


def test_running_is_false_before_and_after_a_dispatch(pool):
    w = pool.launch()
    assert _running(pool, w) is False
    pool.dispatch(nu.DelayedDo(0.3, nu.Noop()), w)
    assert _running(pool, w) is True
    deadline = time.monotonic() + 10
    while _running(pool, w) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert _running(pool, w) is False


def test_carriers_tracks_launches_and_kills(pool):
    assert pool.carriers() == []
    a = pool.launch()
    b = pool.launch()
    assert pool.carriers() == [a, b]
    pool.kill(a)
    assert pool.carriers() == [b]


# --- cancel -----------------------------------------------------------------


def _poll(check, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.01)
    return False


async def test_cancelling_ateleport_cancels_the_remote_body():
    bracket = nu.Provide(ProcessPool, kwargs={"name": "nu-test-cancel-exec"})
    ctx = nu.Context()
    async with bracket._aenter(ctx) as inner:
        pool = inner.get(ProcessPool)
        w = await pool.alaunch()

        call = asyncio.create_task(pool.ateleport(RESIDENT, w))
        await asyncio.sleep(0.2)
        call.cancel()
        with pytest.raises(asyncio.CancelledError):
            await call

        # The carrier still serves, and nothing is left on the books.
        assert await pool.ateleport(nu.Add(2, 2), w) == 4
        assert pool._carriers[w["num"]]._pending == {}


async def test_cancelling_one_exec_leaves_its_siblings_alone():
    bracket = nu.Provide(ProcessPool, kwargs={"name": "nu-test-cancel-one"})
    ctx = nu.Context()
    async with bracket._aenter(ctx) as inner:
        pool = inner.get(ProcessPool)
        w = await pool.alaunch()
        slow = [
            asyncio.create_task(pool.ateleport(nu.DelayedDo(0.3, nu.Noop()), w)) for _ in range(3)
        ]
        doomed = asyncio.create_task(pool.ateleport(nu.DelayedDo(30, nu.Noop()), w))
        await asyncio.sleep(0.1)
        doomed.cancel()
        await asyncio.gather(*slow)
        assert doomed.cancelled()
        assert all(task.done() and not task.cancelled() for task in slow)


def test_cancel_ends_a_dispatched_body(pool):
    w = pool.launch()
    token = pool.dispatch(RESIDENT, w)
    assert _running(pool, w) is True

    pool.cancel(token)
    # The child says cancelled, which closes the token like done.
    assert _poll(lambda: _running(pool, w) is False)
    assert pool.teleport(nu.Add(1, 2), w) == 3


def test_cancel_is_a_no_op_once_finished(pool):
    w = pool.launch()
    token = pool.dispatch(nu.Add(1, 1), w)
    assert _poll(lambda: _running(pool, w) is False)
    pool.cancel(token)
    assert pool.status(token).exit == "ok"
    with pytest.raises(UnknownHandle):
        pool.cancel(RunHandle(token, run=f"{token['run']}-never-issued"))
    with pytest.raises(Unsupported):
        pool.cancel(carrier_handle(pool, 9999))
    assert pool.teleport(nu.Add(1, 2), w) == 3


async def test_carrier_death_raises_on_a_pending_ateleport():
    bracket = nu.Provide(ProcessPool, kwargs={"name": "nu-test-death"})
    ctx = nu.Context()
    async with bracket._aenter(ctx) as inner:
        pool = inner.get(ProcessPool)
        w = await pool.alaunch()
        call = asyncio.create_task(pool.ateleport(nu.DelayedDo(30, nu.Add(1, 1)), w))
        await asyncio.sleep(0.2)
        # Died by itself: not a pool kill, so the pool learns it from the pipe.
        os.kill(_pid_of(pool, w), 9)
        with pytest.raises(CarrierGone) as gone:
            await asyncio.wait_for(call, timeout=10)
        assert (gone.value.cause, gone.value.exitcode) == ("crashed", -9)
        status = await pool.await_exit(w)
        assert isinstance(status, CarrierStatus)
        assert (status.state, status.exitcode) == ("ended", -9)
        assert w not in pool.carriers()
