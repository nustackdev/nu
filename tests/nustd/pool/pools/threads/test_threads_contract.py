"""``nustd.pool.pools.threads``: the docstring claims nothing else pins down.

Every exit and cause a run and a carrier can end with, ``stopping`` told
truthfully, the cause a teleport's ``CarrierGone`` carries, ``cancel`` and
``kill`` refused on the fabric, the bounded history (``UnknownHandle`` past
1024 ends), thread reuse and release, and the async twins under a cancelled
caller. Bodies block on events, not sleeps, so no test here depends on timing.
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest
from _support.pool_bodies import cooperative, fail_body, ok_body, token

import nu
from nustd.pool import (
    CarrierGone,
    PoolClosed,
    UnknownHandle,
    Unsupported,
    carrier_of,
    ops,
)
from nustd.pool.pools import threads


pytestmark = pytest.mark.timeout(60)


def gate() -> tuple[threading.Event, threading.Event, object]:
    """``(started, release, block)``: a body deaf to interrupts that says it started and ends on ``release``."""
    started, release = threading.Event(), threading.Event()

    @nu.host(base=nu.lang.ScalarQuery)
    def block() -> object:
        started.set()
        release.wait(30)
        return "done"

    return started, release, block


@nu.host(base=nu.lang.ScalarQuery)
def thread_name() -> object:
    return threading.current_thread().name


class Broken(nu.Fabric):
    """A fabric whose setup fails, so a ctx providing it fails to enter."""

    def setup(self, ctx: object) -> None:
        raise RuntimeError("no session")


def opened(**kwargs: object) -> threads.ThreadPool:
    pool = threads.ThreadPool(**kwargs)  # type: ignore[arg-type]
    pool.setup(nu.lang.runtime.Context())
    return pool


def pool_threads(name: str) -> list[str]:
    return [t.name for t in threading.enumerate() if t.name.startswith(f"nu:{name}-")]


def until(check: object, seconds: float = 10.0) -> bool:
    """Poll ``check()`` until it is truthy or ``seconds`` passed; whether it was."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():  # type: ignore[operator]
            return True
        time.sleep(0.005)
    return bool(check())  # type: ignore[operator]


def teleporting(pool: threads.ThreadPool, body: object, carrier: object = None) -> tuple:
    """Teleport on a thread of its own; ``(thread, out)`` with the value or the error appended to ``out``."""
    out: list = []

    def go() -> None:
        try:
            out.append(pool.teleport(body, carrier))  # type: ignore[arg-type]
        except BaseException as exc:
            out.append(exc)

    thread = threading.Thread(target=go, daemon=True)
    thread.start()
    return thread, out


# --- exits and causes ---------------------------------------------------------------------


def test_limit_below_one_is_refused():
    with pytest.raises(ValueError, match="limit"):
        threads.ThreadPool(limit=0)


def test_ok_and_failed_runs_end_their_own_carrier_stopped():
    pool = opened(name="exits")
    try:
        good, bad = pool.dispatch(ok_body()), pool.dispatch(fail_body())
        ok, failed = pool.wait(good, 10), pool.wait(bad, 10)
        assert (ok.state, ok.exit, ok.error) == ("ended", "ok", None)
        assert (failed.state, failed.exit) == ("ended", "failed")
        assert isinstance(failed.error, ZeroDivisionError)
        for run in (good, bad):
            carrier = pool.wait(carrier_of(run), 10)
            assert (carrier.state, carrier.cause) == ("ended", "stopped")
            assert carrier.run is None and carrier.queued == ()
            assert carrier.started_at is not None and carrier.ended_at >= carrier.started_at
    finally:
        pool.cleanup()


@pytest.mark.parametrize("verb", ["interrupt", "stop"])
def test_a_body_that_raises_after_it_was_asked_takes_the_verbs_exit_and_keeps_its_error(verb):
    pool = opened(name="asked")
    try:
        run = pool.dispatch(nu.Sequential(ops.until_interrupted(), nu.Div(1, 0)))
        assert until(lambda: pool.status(run).state == "running")
        if verb == "interrupt":
            pool.interrupt(run)
            status = pool.wait(run, 10)
        else:
            status = pool.stop(run, 10)
        assert status.exit == {"interrupt": "interrupted", "stop": "stopped"}[verb]
        assert isinstance(status.error, ZeroDivisionError)
        assert status.interrupted_at is not None
    finally:
        pool.cleanup()


def test_a_placed_run_whose_ctx_fails_to_enter_is_lost_and_its_carrier_init_failed():
    pool = opened(name="init", limit=1, ctx=nu.Provide(Broken))
    try:
        run = pool.dispatch(ok_body())
        status = pool.wait(run, 10)
        assert (status.state, status.exit) == ("ended", "lost")
        assert isinstance(status.error, RuntimeError)
        carrier = pool.status(carrier_of(run))
        assert (carrier.state, carrier.cause) == ("ended", "init_failed")
        with pytest.raises(CarrierGone) as raised:
            pool.teleport(ok_body())
        assert raised.value.cause == "init_failed"
        # The one pool thread survived two failed carriers: a third run is still served.
        assert pool.wait(pool.dispatch(ok_body()), 10).exit == "lost"
        assert len(pool_threads("init")) == 1
    finally:
        pool.cleanup()


@pytest.mark.parametrize("runner", ["sync", "async"])
def test_a_launch_whose_ctx_fails_leaves_no_carrier_and_no_thread(runner):
    pool = opened(name="init-held")
    try:
        with pytest.raises(CarrierGone) as raised:
            if runner == "sync":
                pool.launch(nu.Provide(Broken))
            else:
                asyncio.run(pool.alaunch(nu.Provide(Broken)))
        assert raised.value.cause == "init_failed"
        assert isinstance(raised.value.__cause__, RuntimeError)
        failed = pool.status(raised.value.handle)
        assert (failed.state, failed.cause) == ("ended", "init_failed")
        with pytest.raises(CarrierGone) as refused:
            pool.dispatch(ok_body(), raised.value.handle)
        assert refused.value.cause == "init_failed"
        assert pool.carriers() == []
        assert until(lambda: pool_threads("init-held") == [])
        assert pool.teleport(nu.Add(1, 1), pool.launch()) == 2  # the pool still launches
    finally:
        pool.cleanup()


def test_launch_and_teleport_on_a_closed_pool_raise_pool_closed_with_cause_stopped():
    pool = opened(name="shut")
    carrier = pool.launch()
    pool.cleanup()
    pool.cleanup()  # closing twice changes nothing
    for call in (
        pool.launch,
        lambda: pool.teleport(ok_body()),
        lambda: pool.dispatch(ok_body(), carrier),
    ):
        with pytest.raises(PoolClosed) as raised:
            call()
        assert raised.value.cause == "stopped"
    assert pool.status(carrier).cause == "stopped"


def test_a_revoked_placed_run_never_started_and_its_carrier_never_came_up():
    started, release, block = gate()
    pool = opened(name="revoked", limit=1)
    try:
        pool.dispatch(block())
        assert started.wait(10)
        queued = pool.dispatch(ok_body())
        pending = pool.status(carrier_of(queued))
        assert (pending.state, pending.run, pending.queued) == ("pending", None, (queued,))
        assert pool.revoke(queued) is True
        run, carrier = pool.status(queued), pool.status(carrier_of(queued))
        assert (run.exit, run.started_at) == ("revoked", None)
        assert (carrier.state, carrier.cause, carrier.started_at) == ("ended", "stopped", None)
        assert pool.revoke(queued) is False
    finally:
        release.set()
        pool.cleanup()


def test_stop_on_a_placed_runs_carrier_stops_its_run_or_revokes_it_when_pending():
    pool = opened(name="stop-own", limit=1)
    try:
        running = pool.dispatch(cooperative())
        assert until(lambda: pool.status(running).state == "running")
        queued = pool.dispatch(ok_body())
        dropped = pool.stop(carrier_of(queued), 5)
        assert (dropped.state, dropped.cause) == ("ended", "stopped")
        assert pool.status(queued).exit == "revoked"
        ended = pool.stop(carrier_of(running), 5)
        assert (ended.state, ended.cause) == ("ended", "stopped")
        assert pool.status(running).exit == "stopped"
    finally:
        pool.cleanup()


# --- stopping, told truthfully ------------------------------------------------------------


def test_a_deaf_run_reads_stopping_until_its_body_ends_whatever_is_asked_meanwhile():
    started, release, block = gate()
    pool = opened(name="deaf")
    try:
        run = pool.dispatch(block())
        assert started.wait(10)
        assert pool.stop(run, 0.05).state == "stopping"
        pool.interrupt(run)
        assert pool.revoke(run) is False
        again = pool.stop(run, 0.05)
        assert (again.state, again.exit, again.ended_at) == ("stopping", None, None)
        assert pool.wait(run, 0.05).state == "stopping"  # a wait that times out never raises
        own = pool.wait(carrier_of(run), 0.05)
        assert (own.state, own.run) == ("running", run)
        released_at = time.time()
        release.set()
        ended = pool.wait(run, 10)
        assert (ended.state, ended.exit) == ("ended", "stopped")
        assert ended.ended_at >= released_at
    finally:
        release.set()
        pool.cleanup()


def test_a_stopping_held_carrier_shows_its_run_and_ends_stopped_with_its_ctx_down_once(tmp_path):
    started, release, block = gate()
    log = tmp_path / "ctx"
    pool = opened(name="held-deaf")
    try:
        carrier = pool.launch(token("held", log))
        run = pool.dispatch(block(), carrier)
        assert started.wait(10)
        queued = pool.dispatch(ok_body(), carrier)
        before = pool.status(carrier)
        assert (before.state, before.run, before.queued) == ("running", run, (queued,))
        status = pool.stop(carrier, 0.05)
        assert (status.state, status.cause, status.run) == ("stopping", None, run)
        assert pool.status(queued).exit == "revoked"
        assert pool.status(run).state == "stopping"
        assert pool.carriers() == [carrier]
        assert len(log.read_text().splitlines()) == 1  # up, not down: its run still uses it
        release.set()
        ended = pool.wait(carrier, 10)
        assert (ended.state, ended.cause, ended.run, ended.queued) == ("ended", "stopped", None, ())
        assert pool.status(run).exit == "stopped"
        up, down = log.read_text().splitlines()
        assert (up.split()[0], down.split()[0]) == ("up", "down")
        assert pool.carriers() == []
    finally:
        release.set()
        pool.cleanup()


def test_an_abandoned_run_stays_lost_when_its_body_ends_later_and_its_ctx_comes_down_once(tmp_path):
    started, release, block = gate()
    log = tmp_path / "ctx"
    pool = opened(name="late", grace=0.1)
    carrier = pool.launch(token("late", log))
    run = pool.dispatch(block(), carrier)
    assert started.wait(10)
    pool.cleanup()
    lost = pool.status(run)
    assert (lost.state, lost.exit) == ("ended", "lost")
    assert (pool.status(carrier).state, pool.status(carrier).cause) == ("ended", "stopped")
    assert len(log.read_text().splitlines()) == 1  # the body still runs inside its ctx
    release.set()
    assert until(lambda: len(log.read_text().splitlines()) == 2)
    assert until(lambda: pool_threads("late") == [])
    assert pool.status(run) == lost  # no second end: exit, error and ended_at unchanged
    assert pool.status(carrier).errors == ()


def test_the_close_waits_no_longer_than_grace_and_a_teleport_on_the_lost_run_raises():
    started, release, block = gate()
    pool = opened(name="close", grace=0.2)
    thread, out = teleporting(pool, block())
    assert started.wait(10)
    begin = time.monotonic()
    pool.cleanup()
    took = time.monotonic() - begin
    thread.join(10)
    release.set()
    assert 0.2 <= took < 5.0
    (error,) = out
    assert isinstance(error, CarrierGone)
    assert error.cause == "stopped"
    assert until(lambda: pool_threads("close") == [])


# --- teleport errors ----------------------------------------------------------------------


def test_a_teleport_whose_pending_run_is_revoked_raises_carrier_gone_stopped():
    started, release, block = gate()
    pool = opened(name="tp-revoke", limit=1)
    try:
        pool.dispatch(block())
        assert started.wait(10)
        thread, out = teleporting(pool, ok_body())
        assert until(lambda: pool._book.queued())
        (record,) = pool._book.queued()
        assert pool.revoke(record.handle) is True
        thread.join(10)
        (error,) = out
        assert isinstance(error, CarrierGone)
        assert error.cause == "stopped"
        assert error.handle == carrier_of(record.handle)
    finally:
        release.set()
        pool.cleanup()


def test_a_teleport_to_an_ended_held_carrier_raises_carrier_gone_stopped():
    pool = opened(name="tp-ended")
    try:
        carrier = pool.launch()
        assert pool.stop(carrier, 5).cause == "stopped"
        with pytest.raises(CarrierGone) as raised:
            pool.teleport(ok_body(), carrier)
        assert raised.value.cause == "stopped"
        assert not isinstance(raised.value, PoolClosed)
    finally:
        pool.cleanup()


# --- the verbs it lacks -------------------------------------------------------------------


def test_cancel_and_kill_are_refused_on_the_fabric_and_leave_the_run_alone():
    pool = opened(name="caps")
    try:
        run = pool.dispatch(cooperative())
        assert until(lambda: pool.status(run).state == "running")
        refusals = [
            ("cancel", lambda: pool.cancel(run)),
            ("kill", lambda: pool.kill(run)),
            ("kill", lambda: pool.kill(carrier_of(run))),
            ("cancel", lambda: asyncio.run(pool.acancel(run))),
            ("kill", lambda: asyncio.run(pool.akill(run))),
        ]
        for verb, call in refusals:
            with pytest.raises(Unsupported) as raised:
                call()
            assert (raised.value.kind, raised.value.verb) == ("threads", verb)
            assert str(raised.value) == f"threads pool does not support {verb!r}"
        status = pool.status(run)
        assert (status.state, status.interrupted_at) == ("running", None)
    finally:
        pool.cleanup()


# --- bounded history ----------------------------------------------------------------------


def test_only_the_last_1024_ended_runs_and_carriers_stay_readable():
    pool = opened(name="kept", limit=4)
    try:
        held = pool.launch()
        runs = [pool.dispatch(nu.Add(1, 1)) for _ in range(1064)]
        assert until(lambda: not pool._book.live(), 30)
        assert until(lambda: len(pool._carriers.live()) == 1, 30)
        for gone in runs[:16]:  # 40 are gone; ends are near dispatch order, not exactly
            for call in (pool.status, pool.interrupt, pool.revoke):
                with pytest.raises(UnknownHandle):
                    call(gone)
            with pytest.raises(UnknownHandle):
                pool.wait(gone, 1)
            with pytest.raises(UnknownHandle):
                pool.stop(gone, 1)
            with pytest.raises(UnknownHandle):
                pool.status(carrier_of(gone))
            with pytest.raises(UnknownHandle):
                pool.wait(carrier_of(gone), 1)
        for kept in runs[64:]:
            assert pool.status(kept).exit == "ok"
            assert pool.status(carrier_of(kept)).cause == "stopped"
        assert len(pool._book._ended) == len(pool._carriers._ended) == 1024
        # A live carrier is never evicted, and the pool never grew past its limit.
        assert pool.status(held).state == "running"
        assert pool.teleport(nu.Add(1, 1), held) == 2
        assert len(pool_threads("kept")) == 5
    finally:
        pool.cleanup()


def test_a_held_carrier_keeps_its_last_16_errors_oldest_first():
    pool = opened(name="errors")
    try:
        carrier = pool.launch()
        runs = [pool.dispatch(fail_body(), carrier) for _ in range(20)]
        assert pool.wait(runs[-1], 10).exit == "failed"
        errors = pool.status(carrier).errors
        assert [rid for rid, _ in errors] == [str(run["run"]) for run in runs[-16:]]
    finally:
        pool.cleanup()


# --- threads: reused, bounded, released ---------------------------------------------------


def test_pool_threads_are_reused_up_to_limit_and_all_leave_at_close():
    pool = opened(name="reuse", limit=2)
    try:
        held = pool.launch()
        names = {pool.teleport(thread_name()) for _ in range(30)}
        assert names <= {"nu:reuse-t0", "nu:reuse-t1"}
        assert pool.teleport(thread_name(), held) == "nu:reuse-c0"
        assert set(pool_threads("reuse")) <= {"nu:reuse-t0", "nu:reuse-t1", "nu:reuse-c0"}
    finally:
        pool.cleanup()
    assert until(lambda: pool_threads("reuse") == [])


# --- the async twins under a cancelled caller ---------------------------------------------


async def test_a_cancelled_ateleport_revokes_its_pending_run_and_interrupts_its_running_one():
    pool = threads.ThreadPool(name="tp-cancel", limit=1)
    await pool.asetup(nu.lang.runtime.Context())
    try:
        first = asyncio.ensure_future(pool.ateleport(cooperative()))
        while not [r for r in pool._book.live() if r.state == "running"]:
            await asyncio.sleep(0.005)
        (running,) = pool._book.live()
        second = asyncio.ensure_future(pool.ateleport(ok_body()))
        while not pool._book.queued():
            await asyncio.sleep(0.005)
        (queued,) = pool._book.queued()
        second.cancel()
        with pytest.raises(asyncio.CancelledError):
            await second
        assert pool.status(queued.handle).exit == "revoked"
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert (await pool.await_exit(running.handle, 10)).exit == "interrupted"
    finally:
        await pool.acleanup()


async def test_a_cancelled_astop_leaves_the_run_asked_to_stop():
    started, release, block = gate()
    pool = threads.ThreadPool(name="astop-cancel")
    await pool.asetup(nu.lang.runtime.Context())
    try:
        run = await pool.adispatch(block())
        assert await asyncio.to_thread(started.wait, 10)
        stop = asyncio.ensure_future(pool.astop(run, 30))
        while pool.status(run).state != "stopping":
            await asyncio.sleep(0.005)
        stop.cancel()
        with pytest.raises(asyncio.CancelledError):
            await stop
        assert pool.status(run).state == "stopping"
        release.set()
        assert (await pool.await_exit(run, 10)).exit == "stopped"
    finally:
        release.set()
        await pool.acleanup()


async def test_acleanup_with_a_deaf_body_keeps_the_loop_running_and_returns_by_grace():
    started, release, block = gate()
    pool = threads.ThreadPool(name="aclose", grace=0.3)
    await pool.asetup(nu.lang.runtime.Context())
    run = await pool.adispatch(block())
    assert await asyncio.to_thread(started.wait, 10)
    ticks = 0

    async def tick() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    ticker = asyncio.ensure_future(tick())
    begin = time.monotonic()
    await pool.acleanup()
    took = time.monotonic() - begin
    ticker.cancel()
    release.set()
    assert 0.3 <= took < 5.0
    assert ticks >= 3  # the loop ran while the close waited
    assert pool.status(run).exit == "lost"


# --- the preset ---------------------------------------------------------------------------


def test_two_tagged_pools_in_one_scope_each_answer_for_their_own_runs():
    io, cpu = threads.Pool("io"), threads.Pool("cpu")
    names, _ = nu.run(
        threads.pool(
            name="io",
            tags=("io",),
            body=threads.pool(
                name="cpu",
                tags=("cpu",),
                body=nu.List.of(
                    io.teleport(thread_name()),
                    cpu.teleport(thread_name()),
                    cpu.teleport(thread_name(), cpu.launch()),
                ),
            ),
        )
    )
    assert list(names) == ["nu:io-t0", "nu:cpu-t0", "nu:cpu-c0"]
    assert until(lambda: pool_threads("io") == [] and pool_threads("cpu") == [])


def test_the_preset_refuses_a_limit_under_one_when_the_pool_opens():
    tree = threads.pool(limit=nu.Sub(1, 1), body=nu.Add(1, 1))
    with pytest.raises(ValueError, match="limit"):
        nu.run(tree)
