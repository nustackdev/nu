"""The ladder, the toolkit verbs and the status record. Real processes, checked by pid.

The close and ``Stop`` climb one ladder under one budget: the ``stop`` frame,
SIGINT at 60% of ``grace``, SIGTERM at 80%, SIGKILL at 95%, done by
``grace``. Each kind of carrier here is built to end at one rung:

- cooperative: an idle loop or an async body, gone on the frame, exit 0
- sync-stuck: a busy loop the frame never reaches, ended by SIGINT, exit 0
- deaf to SIGINT: a busy loop that swallows ``KeyboardInterrupt``, ended by
  SIGTERM (``SystemExit``), exit 143
- wedged: deaf to SIGINT and ignoring SIGTERM, ended by SIGKILL, exit -9
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import os
import signal
import subprocess
import sys
import threading
import time

import pytest
from _support.pool_carriers import (
    RESIDENT,
    AGuarded,
    DeafSlowTouch,
    Die,
    ForkSleeper,
    IgnoreTerm,
    LingerAfterSend,
    SlowInit,
    Spin,
    Stubborn,
    Touch,
    carrier_handle,
    runs_on,
)

import nu
from nustd.pool import Cancel, Carriers, Dispatch, Launch, Status, Stop
from nustd.pool.pools import mp
from nustd.pool.pools.mp import (
    Cancelled,
    CarrierGone,
    ProcessPool,
    ProcessPoolRef,
    UnknownHandle,
    fabric,
)
from nustd.pool.pools.mp import pool as pool_preset


MP = ProcessPoolRef()


pytestmark = pytest.mark.slow

TERMED = 128 + signal.SIGTERM
KILLED = -signal.SIGKILL
# What a close or a stop may overrun its budget by.
EPSILON = 0.3


class Local(nu.Shape):
    """The carrier a tree launched, held for the rest of the tree."""

    w = nu.mem.IntRef.slot()


W = Local.w


# --- helpers ----------------------------------------------------------------


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def _dead(pid: int) -> bool:
    """Gone, or a zombie nobody has reaped yet."""
    if not _pid_alive(pid):
        return True
    out = subprocess.run(  # noqa: S603
        ["/bin/ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False
    ).stdout.strip()
    return out == "" or out.startswith("Z")


def _wait(check, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.01)
    return False


async def _until(check, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        await asyncio.sleep(0.01)
    return False


@pytest.fixture
def pool():
    p = ProcessPool(name="nu-test-ladder", grace=2.0)
    p.setup(None)  # type: ignore[arg-type]
    try:
        yield p
    finally:
        p.cleanup()


def _mixed(pool: ProcessPool) -> dict[str, int]:
    """One carrier per rung, each already in the state that makes it end there."""
    carriers = {
        "cooperative": pool.launch(),
        "sync_stuck": pool.launch(),
        "deaf_to_int": pool.launch(),
        "wedged": pool.launch(nu.Provide(IgnoreTerm, kwargs={})),
    }
    pool.dispatch(RESIDENT, carriers["cooperative"])
    pool.dispatch(Spin(60), carriers["sync_stuck"])
    pool.dispatch(Stubborn(60), carriers["deaf_to_int"])
    pool.dispatch(Stubborn(60), carriers["wedged"])
    time.sleep(0.2)  # every busy loop is holding its carrier's loop by now
    return carriers


# Where each kind ends, as (exit code, cause, earliest share of grace, latest share).
RUNGS = {
    "cooperative": (0, "stopped", 0.0, 0.6),
    "sync_stuck": (0, "stopped", 0.6, 0.8),
    "deaf_to_int": (TERMED, "killed", 0.8, 0.95),
    "wedged": (KILLED, "killed", 0.95, 1.0),
}


def _watch_exits(pool: ProcessPool, carriers: dict[str, int]) -> dict[str, float]:
    """When each carrier's exit lands, measured by a thread per carrier blocked in ``wait``."""
    ended: dict[str, float] = {}

    def watch(kind: str, num: int) -> None:
        pool.wait(num)
        ended[kind] = time.monotonic()

    for kind, num in carriers.items():
        threading.Thread(target=watch, args=(kind, num), daemon=True).start()
    return ended


def _assert_rungs(pool, carriers, ended, start, grace):
    for kind, num in carriers.items():
        code, cause, earliest, latest = RUNGS[kind]
        status = pool.status(num)
        assert (kind, status.state, status.exitcode, status.cause) == (kind, "ended", code, cause)
        took = ended[kind] - start
        assert earliest * grace - 0.05 <= took < latest * grace + EPSILON, (kind, took)
        assert _dead(status.handle["pid"])


# --- the ladder ---------------------------------------------------------------


def test_close_climbs_one_ladder_for_every_carrier_within_grace():
    pool = ProcessPool(name="nu-test-mixed", grace=2.0)
    pool.setup(None)  # type: ignore[arg-type]
    carriers = _mixed(pool)
    ended = _watch_exits(pool, carriers)

    start = time.monotonic()
    pool.cleanup()
    took = time.monotonic() - start
    assert took < pool.grace + EPSILON
    assert _wait(lambda: len(ended) == len(carriers), timeout=1.0)
    _assert_rungs(pool, carriers, ended, start, pool.grace)


async def test_acleanup_climbs_the_same_ladder_and_never_blocks_the_loop():
    pool = ProcessPool(name="nu-test-amixed", grace=2.0)
    pool.setup(None)  # type: ignore[arg-type]
    carriers = _mixed(pool)
    ended = _watch_exits(pool, carriers)

    ticks: list[float] = []

    async def ticker() -> None:
        while True:
            ticks.append(time.monotonic())
            await asyncio.sleep(0.01)

    tick = asyncio.create_task(ticker())
    await asyncio.sleep(0.05)
    start = time.monotonic()
    await pool.acleanup()
    took = time.monotonic() - start
    tick.cancel()

    assert took < pool.grace + EPSILON
    during = [t for t in ticks if start <= t <= start + took]
    gaps = [b - a for a, b in itertools.pairwise(during)]
    assert len(during) >= took / 0.01 * 0.5  # the loop kept turning the whole time
    assert max(gaps) < 0.1
    assert _wait(lambda: len(ended) == len(carriers), timeout=1.0)
    _assert_rungs(pool, carriers, ended, start, pool.grace)


def test_stop_on_a_cooperative_carrier_runs_finally_and_teardown(tmp_path):
    torn, fin = tmp_path / "torn", tmp_path / "finally"
    pool = ProcessPool(name="nu-test-stop", ctx=nu.Provide(Touch, kwargs={"path": str(torn)}))
    pool.setup(None)  # type: ignore[arg-type]
    try:
        w = pool.launch()
        pool.dispatch(AGuarded(str(fin), 60), w)
        start = time.monotonic()
        status = pool.stop(w)
        assert time.monotonic() - start < 1.0
        assert (status.state, status.exitcode, status.cause) == ("ended", 0, "stopped")
        assert fin.read_text() == "finally ran"
        assert torn.read_text() == "torn down"
        assert w not in pool.carriers()
    finally:
        pool.cleanup()


def test_a_stop_right_behind_the_ack_finds_the_body_started(pool, tmp_path):
    """A stop sent the moment the ack is in still unwinds a body, not a job that never began.

    The carrier may be inside the ack's send as the stop frame lands. The
    ack says the run started: the body gets its first step before the next
    frame is read, so the stop cancels it inside its ``try``.
    """
    fin = tmp_path / "finally"
    w = pool.launch()
    # Every send lingers: the stop frame is in before the loop is back from the ack.
    pool.teleport(LingerAfterSend(0.3), w)
    pool.dispatch(AGuarded(str(fin), 60), w)
    status = pool.stop(w)
    assert (status.state, status.exitcode, status.cause) == ("ended", 0, "stopped")
    assert fin.read_text() == "finally ran"


def test_stop_on_a_wedged_carrier_ends_by_sigkill_within_grace(pool):
    w = pool.launch(nu.Provide(IgnoreTerm, kwargs={}))
    pool.dispatch(Stubborn(60), w)
    time.sleep(0.1)
    start = time.monotonic()
    status = pool.stop(w, grace=1.0)
    took = time.monotonic() - start
    assert 0.9 <= took < 1.0 + EPSILON
    assert (status.state, status.exitcode, status.cause) == ("ended", KILLED, "killed")
    assert _dead(status.handle["pid"])


def test_a_stop_that_ended_on_its_own_past_the_sigterm_rung_reads_stopped(pool, tmp_path):
    """The SIGTERM rung went out, yet the teardown finished by itself and the carrier exited 0.

    Nothing was forced: SIGTERM ends a carrier with 143, never 0.
    """
    mark = tmp_path / "torn"
    w = pool.launch(nu.Provide(DeafSlowTouch, kwargs={"path": str(mark), "seconds": 6.8}))
    # SIGTERM at 6.4s, the teardown ends at 6.8s, SIGKILL at 7.6s: room for a loaded machine.
    status = pool.stop(w, grace=8.0)
    assert mark.read_text() == "torn down"
    assert (status.state, status.exitcode, status.cause) == ("ended", 0, "stopped")


async def test_astop_on_a_wedged_carrier_ends_by_sigkill_within_grace(pool):
    w = await pool.alaunch(nu.Provide(IgnoreTerm, kwargs={}))
    await pool.adispatch(Stubborn(60), w)
    await asyncio.sleep(0.1)
    ctx = nu.Context().bind(ProcessPool, pool)
    start = time.monotonic()
    status, _ = await nu.arun(Stop(MP, target=nu.Literal(w), grace=1.0), ctx)
    assert 0.9 <= time.monotonic() - start < 1.0 + EPSILON
    assert (status.exitcode, status.cause) == (KILLED, "killed")


async def test_a_cancelled_astop_kills_the_carrier(pool):
    w = await pool.alaunch(nu.Provide(IgnoreTerm, kwargs={}))
    await pool.adispatch(Stubborn(60), w)
    task = asyncio.create_task(pool.astop(w, grace=10.0))
    await asyncio.sleep(0.2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    status = await pool.await_exit(w, timeout=2.0)
    assert (status.state, status.exitcode, status.cause) == ("ended", KILLED, "killed")


def test_stop_on_a_gone_carrier_answers_its_record(pool):
    w = pool.launch()
    first = pool.stop(w)
    assert pool.stop(w) == first
    with pytest.raises(UnknownHandle):
        pool.stop(carrier_handle(pool, 999))


# --- death seen by pid ----------------------------------------------------------


def test_the_exit_watch_uses_the_platform_mechanism(pool):
    """A pidfd on Linux (the syscall when ``os`` lacks it), a kqueue on mac. Never the sentinel."""
    w = pool.launch()
    kind = pool._carriers[w["num"]]._watch.kind
    if sys.platform.startswith("linux"):
        assert kind == "pidfd"
    elif sys.platform == "darwin":
        assert kind == "kqueue"
    else:
        pytest.skip(f"no exit watch expectation for {sys.platform}")


async def test_a_crash_is_seen_by_pid_while_a_forked_child_holds_the_pipe(pool):
    """A plain fork keeps every descriptor: only the pid watch sees the carrier go.

    Bounded hard: with the pid watch missing this would wait out the child.
    """
    w = await pool.alaunch()
    child = await asyncio.wait_for(pool.ateleport(ForkSleeper(20), w), 5.0)
    assert _pid_alive(child)
    start = time.monotonic()
    with pytest.raises(CarrierGone) as gone:
        await asyncio.wait_for(pool.ateleport(Die(3), w), 5.0)
    assert time.monotonic() - start < 1.0
    assert (gone.value.cause, gone.value.exitcode, gone.value.handle["num"]) == (
        "crashed",
        3,
        w["num"],
    )
    assert w not in pool.carriers()
    status = pool.wait(w, timeout=1.0)
    assert (status.state, status.exitcode, status.cause) == ("ended", 3, "crashed")
    assert _wait(lambda: _dead(child), timeout=2.0)  # swept with the group


def test_carriers_drops_a_carrier_that_died_by_itself(pool):
    a, b = pool.launch(), pool.launch()
    os.kill(pool.status(a).handle["pid"], signal.SIGKILL)
    assert pool.wait(a, timeout=5.0).exitcode == KILLED
    assert pool.carriers() == [b]
    ctx = nu.Context().bind(ProcessPool, pool)
    assert nu.run(nu.Collect(Carriers(MP)), ctx)[0] == [b]
    assert pool.status(a).cause == "crashed"  # not the pool's own kill


def test_exited_records_are_bounded(pool, monkeypatch):
    monkeypatch.setattr(fabric, "_KEPT_EXITED", 2)
    ids = [pool.launch() for _ in range(3)]
    for w in ids:
        pool.kill(w)
    with pytest.raises(UnknownHandle):
        pool.status(ids[0])
    assert [pool.status(w).state for w in ids[1:]] == ["ended", "ended"]


async def test_a_teleport_keeps_its_value_when_history_drops_its_run(pool):
    """More runs end than the history keeps while a teleport waits: it still yields its own value."""
    pool._book._kept = 2
    w = await pool.alaunch()
    out = await asyncio.gather(*(pool.ateleport(nu.Add(i, 1), w) for i in range(20)))
    assert out == list(range(1, 21))
    assert len(pool._book._ended) == 2  # the history bound still holds


# --- interrupt ----------------------------------------------------------------


async def test_sigint_ends_the_run_cancelled_and_the_carrier_serves_on(pool):
    w = await pool.alaunch()
    stuck = asyncio.create_task(pool.ateleport(Spin(30), w))
    await asyncio.sleep(0.3)
    assert len(runs_on(pool, w)) == 1

    start = time.monotonic()
    pool._carriers[w["num"]]._signal(signal.SIGINT)  # below the protocol: a rung, or a Ctrl+C
    with pytest.raises(Cancelled) as interrupted:
        await asyncio.wait_for(stuck, 2.0)
    assert interrupted.value.handle["num"] == w["num"]
    assert time.monotonic() - start < 1.0
    assert await _until(lambda: pool.status(w).run is None)
    assert pool.status(w).state == "running"
    assert await pool.ateleport(nu.Add(1, 2), w) == 3

    # And again, from the sync path.
    outcome: list[object] = []
    t = threading.Thread(
        target=lambda: outcome.append(_catch(lambda: pool.teleport(Spin(30), w))), daemon=True
    )
    t.start()
    await asyncio.sleep(0.3)
    pool._carriers[w["num"]]._signal(signal.SIGINT)
    t.join(timeout=2.0)
    assert isinstance(outcome[0], Cancelled)
    assert await pool.ateleport(nu.Add(2, 2), w) == 4


def _catch(call):
    try:
        return call()
    except BaseException as exc:
        return exc


PARALLEL_SPIN = nu.Parallel((Spin(4), "async"), (Spin(4), "async"))


async def test_interrupt_reaches_a_sync_body_in_a_sub_task(pool):
    """A body whose sync stretch runs in a task of its own: still interrupted at once."""
    w = await pool.alaunch()
    call = asyncio.create_task(pool.ateleport(PARALLEL_SPIN, w))
    await asyncio.sleep(0.5)
    start = time.monotonic()
    pool._carriers[w["num"]]._signal(signal.SIGINT)
    with pytest.raises(Cancelled):
        await asyncio.wait_for(call, 3.0)
    assert time.monotonic() - start < 1.0
    assert await _until(lambda: pool.status(w).run is None)
    assert await pool.ateleport(nu.Add(1, 1), w) == 2


def test_stop_reaches_a_sync_body_in_a_sub_task_at_the_sigint_rung(tmp_path):
    torn = tmp_path / "torn"
    pool = ProcessPool(name="nu-test-substop", ctx=nu.Provide(Touch, kwargs={"path": str(torn)}))
    pool.setup(None)  # type: ignore[arg-type]
    try:
        w = pool.launch()
        pool.dispatch(PARALLEL_SPIN, w)
        time.sleep(0.3)
        start = time.monotonic()
        status = pool.stop(w, grace=2.0)
        took = time.monotonic() - start
        assert 1.15 <= took < 1.6  # the SIGINT rung, not SIGKILL
        assert (status.exitcode, status.cause) == (0, "stopped")
        assert torn.read_text() == "torn down"
    finally:
        pool.cleanup()


def test_run_verbs_on_a_run_whose_carrier_is_gone_are_no_ops(pool):
    w = pool.launch()
    t = pool.dispatch(RESIDENT, w)
    pool.kill(w)
    pool.cancel(t)
    pool.interrupt(t)
    assert pool.revoke(t) is False
    assert pool.status(t).exit == "killed"


# --- status -----------------------------------------------------------------


async def test_status_through_a_whole_life():
    pool = ProcessPool(name="nu-test-status", grace=1.0)
    await pool.asetup(None)  # type: ignore[arg-type]
    try:
        launching = asyncio.create_task(pool.alaunch(nu.Provide(SlowInit, kwargs={"seconds": 0.6})))
        assert await _until(lambda: 0 in pool._carriers)
        first = carrier_handle(pool, 0)
        assert pool.status(first).state == "pending"
        assert pool.status(first).started_at is None
        w = await launching
        assert w["num"] == 0
        assert pool.status(w).state == "running"
        assert pool.status(w).handle.get("pgid") == pool.status(w).handle["pid"]

        run = await pool.adispatch(RESIDENT, w)
        status = pool.status(w)
        assert (status.state, status.run) == ("running", run)
        await pool.acancel(run)
        assert (await pool.await_exit(run, 5)).exit == "cancelled"
        assert await _until(lambda: pool.status(w).run is None)
        assert pool.status(w).state == "running"

        # Stopping: a stop under way on a carrier that does not answer the frame.
        await pool.adispatch(Stubborn(60), w)
        stopping = asyncio.create_task(pool.astop(w))
        assert await _until(lambda: pool.status(w).state == "stopping")
        status = await stopping
        # Deaf to the frame and to SIGINT: the SIGTERM rung ends it, the pool's own signal.
        assert (status.state, status.exitcode, status.cause) == ("ended", TERMED, "killed")

        crashing = await pool.alaunch()
        with pytest.raises(CarrierGone):
            await pool.ateleport(Die(5), crashing)
        status = pool.status(crashing)
        assert (status.state, status.exitcode, status.cause) == ("ended", 5, "crashed")
        assert status.run is None
        assert (
            status.handle["pid"]
            and status.handle["title"] == f"nu:nu-test-status-{crashing['num']}"
        )
    finally:
        await pool.acleanup()


# --- dispatch and cancel ------------------------------------------------------


async def test_dispatch_yields_a_run_handle_that_cancel_takes(tmp_path):
    fin = tmp_path / "finally"
    statuses: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(status: object) -> None:
        statuses.append(status)

    body = nu.let(
        lambda run: nu.Sequential(
            keep(Status(MP, target=W)),
            Cancel(MP, run=run),
            nu.Delay(0.3),
            keep(Status(MP, target=W)),
        ),
        run=Dispatch(MP, AGuarded(str(fin), 60), W),
    )
    tree = pool_preset(name="nu-test-cancel", body=nu.mem.let(Local, body, w=Launch(MP)))
    await nu.arun(tree)
    busy, after = statuses
    assert busy.state == "running" and busy.run is not None
    assert after.run is None
    assert fin.read_text() == "finally ran"


def test_a_dispatched_bodys_error_is_logged_and_kept_on_status(pool, caplog):
    w = pool.launch()
    with caplog.at_level(logging.ERROR, logger="nustd.pool.pools.mp"):
        run = pool.dispatch(nu.Div(1, 0), w)
        assert _wait(lambda: pool.status(w).errors != ())
    ((failed, exc),) = pool.status(w).errors
    assert failed == run["run"]
    assert isinstance(exc, ZeroDivisionError)
    assert any("raised ZeroDivisionError" in r.getMessage() for r in caplog.records)
    assert pool.status(w).state == "running"  # the carrier is fine


# --- tagged refs --------------------------------------------------------------


def test_two_tagged_pools_in_one_scope():
    a, b = mp.Pool("a"), mp.Pool("b")
    statuses: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(status: object) -> None:
        statuses.append(status)

    body = nu.let(
        lambda wa: nu.let(
            lambda wb: nu.Sequential(
                keep(a.status(wa)),
                keep(b.status(wb)),
                keep(b.stop(wb)),
                keep(a.status(wa)),
            ),
            wb=b.launch(),
        ),
        wa=a.launch(),
    )
    tree = pool_preset(name="pb", tags=("b",), body=pool_preset(name="pa", tags=("a",), body=body))
    nu.run(tree)
    in_a, in_b, stopped_b, still_a = statuses
    assert (in_a.handle["title"], in_b.handle["title"]) == ("nu:pa-0", "nu:pb-0")
    assert stopped_b.state == "ended"
    assert still_a.state == "running"  # stopping b's carrier 0 left a's carrier 0 alone


def test_a_tagged_pool_is_not_the_untagged_one():
    tree = pool_preset(name="pa", tags=("a",), body=Launch(MP))
    with pytest.raises(RuntimeError, match="no pool is bound"):
        nu.run(tree)
