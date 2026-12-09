"""mp's two queues: one run at a time on a held carrier, and the pool queue past ``limit``.

Direct fabric calls, real processes. The protocol-level cases live in the
shared conformance suite; these pin what is mp's own: reserved carrier ids
for runs in the pool queue, the order runs start in, the slot a placed
carrier frees when it ends, and verbs on runs that never started.
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest
from _support.pool_bodies import cooperative, ok_body

import nu
from nustd.pool import carrier_of
from nustd.pool.pools.mp import PoolClosed, ProcessPool


pytestmark = pytest.mark.timeout(60)


@pytest.fixture
def pool():
    p = ProcessPool(name="nu-test-queues", grace=2.0, limit=2)
    p.setup(None)  # type: ignore[arg-type]
    try:
        yield p
    finally:
        p.cleanup()


def _until(check, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.01)
    return False


def test_limit_is_checked():
    with pytest.raises(ValueError, match="limit"):
        ProcessPool(limit=0)


def test_runs_past_the_limit_wait_in_order_on_reserved_carriers(pool):
    runs = [pool.dispatch(cooperative()) for _ in range(4)]
    states = [pool.status(r).state for r in runs]
    assert states == ["running", "running", "pending", "pending"]
    # A queued run names the carrier it will get; its pid comes with the carrier.
    waiting = runs[2]
    assert "pid" not in waiting and waiting["carrier"] != runs[0]["carrier"]

    pool.interrupt(runs[0])
    assert pool.wait(runs[0], 10).exit == "interrupted"
    assert _until(lambda: pool.status(runs[2]).state == "running")
    assert pool.status(runs[3]).state == "pending"  # the oldest goes first
    carrier = pool.status(carrier_of(runs[2]))
    assert carrier.handle["carrier"] == runs[2]["carrier"]
    assert carrier.handle["pid"] > 0
    assert carrier.run is not None and carrier.run["run"] == runs[2]["run"]

    for run in runs[1:]:
        pool.interrupt(run)
    for run in runs[1:]:
        assert pool.wait(run, 10).exit == "interrupted"


def test_a_teleport_past_the_limit_waits_for_a_slot(pool):
    held = [pool.dispatch(cooperative()) for _ in range(2)]
    answers: list = []
    waiter = threading.Thread(target=lambda: answers.append(pool.teleport(nu.Add(20, 22))))
    waiter.start()
    time.sleep(0.3)
    assert answers == []
    pool.interrupt(held[0])
    waiter.join(10)
    assert answers == [42]
    pool.interrupt(held[1])


def test_held_carriers_do_not_count_toward_the_limit(pool):
    carriers = [pool.launch() for _ in range(2)]
    run = pool.dispatch(ok_body())
    assert pool.wait(run, 10).exit == "ok"
    assert pool.carriers() == carriers


@pytest.mark.parametrize("verb", ["cancel", "stop", "kill"])
def test_ending_a_run_in_the_pool_queue_revokes_it_there(pool, verb, tmp_path):
    busy = [pool.dispatch(cooperative()) for _ in range(2)]
    queued = pool.dispatch(ok_body())
    getattr(pool, verb)(queued)
    status = pool.wait(queued, 5)
    assert status.exit == "revoked"
    assert status.started_at is None
    for run in busy:
        pool.interrupt(run)
        assert pool.wait(run, 10).exit == "interrupted"


def test_an_ended_run_keeps_its_record_not_its_body(pool):
    # The book keeps the last ended records readable, each with its ticket:
    # a ticket still holding the shipped body would hold one pickled copy a run.
    c = pool.launch()
    sent = pool.dispatch(ok_body(), c)
    assert pool.wait(sent, 10).exit == "ok"
    busy = pool.dispatch(cooperative(), c)
    behind = pool.dispatch(ok_body(), c)  # queued on the busy carrier
    revoked = pool.dispatch(ok_body(), c)
    assert pool._book.find(revoked).data.payload  # waiting: its body is still to send
    pool.cancel(revoked)
    assert pool.wait(revoked, 5).exit == "revoked"
    pool.kill(c)  # the carrier goes with a run still queued on it
    assert pool.wait(busy, 10).exit == "killed"
    assert pool.wait(behind, 10).exit == "revoked"
    for run in (sent, busy, behind, revoked):
        assert pool.status(run).state == "ended"
        assert pool._book.find(run).data.payload == b""


def test_an_interrupt_asked_while_queued_is_set_when_the_run_starts(pool):
    c = pool.launch()
    first = pool.dispatch(cooperative(), c)
    second = pool.dispatch(cooperative(), c)
    pool.interrupt(second)
    assert pool.status(second).state == "pending"
    pool.interrupt(first)
    assert pool.wait(first, 10).exit == "interrupted"
    assert pool.wait(second, 10).exit == "interrupted"
    assert pool.status(second).started_at is not None


def test_close_revokes_the_pool_queue_and_answers_a_waiting_teleport():
    pool = ProcessPool(name="nu-test-queues-close", grace=1.0, limit=1)
    pool.setup(None)  # type: ignore[arg-type]
    outcome: list = []
    try:
        busy = pool.dispatch(cooperative())
        queued = pool.dispatch(ok_body())

        def call() -> None:
            try:
                outcome.append(pool.teleport(nu.Add(1, 1)))
            except BaseException as exc:
                outcome.append(exc)

        waiter = threading.Thread(target=call)
        waiter.start()
        time.sleep(0.2)
    finally:
        pool.cleanup()
    waiter.join(5)
    assert isinstance(outcome[0], PoolClosed)
    assert pool.status(queued).exit == "revoked"
    assert pool._book.find(queued).data.payload == b""  # its record stays, its body does not
    assert pool.status(busy).exit not in ("ok", "failed")


async def test_adispatch_past_the_limit_returns_pending_at_once():
    pool = ProcessPool(name="nu-test-queues-async", grace=1.0, limit=1)
    await pool.asetup(None)  # type: ignore[arg-type]
    try:
        busy = await pool.adispatch(cooperative())
        start = time.monotonic()
        queued = await pool.adispatch(ok_body())
        assert time.monotonic() - start < 0.5
        assert pool.status(queued).state == "pending"
        await pool.ainterrupt(busy)
        assert (await pool.await_exit(queued, 10)).exit == "ok"
        assert await asyncio.wait_for(pool.ateleport(nu.Add(2, 3)), 10) == 5
    finally:
        await pool.acleanup()
