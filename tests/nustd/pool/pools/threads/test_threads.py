"""``nustd.pool.pools.threads``: what the thread pool adds over the conformance suite.

Queueing past ``limit`` and revoking from the queue, both runners,
the refusal of async-only bodies, a dispatch that never blocks the loop,
the dispatcher's contextvars in the thread, the provide-site base Context
and ``ctx``, held carriers (their own thread, their ctx failing to enter,
errors kept, ``limit`` not counting them), teleport errors, ``strict``, the
verbs it lacks, and a close that abandons a stuck body by ``grace`` without
holding up the interpreter's exit.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextvars
import gc
import json
import os
import socket
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import _support
import pytest
from _support.pool_bodies import Mark, Marker, Spin, cooperative, ok_body, polling, stubborn

import nu
import nustd.pool as protocol
from nustd.pool import (
    CarrierGone,
    CarrierHandle,
    PoolClosed,
    PoolError,
    RunHandle,
    UnknownHandle,
    Unsupported,
    carrier_of,
)
from nustd.pool.fabric import Flag, RunRecord
from nustd.pool.pools import threads


pytestmark = pytest.mark.timeout(60)

POOL = threads.Pool()
VAR: contextvars.ContextVar[str] = contextvars.ContextVar("nustd_threads_test_var")


def keeper() -> tuple[list, object]:
    """A list and a host action that appends what it is given to it."""
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


class CallerOnly(nu.Fabric):
    """A fabric bound only at the dispatch site, never where the pool was provided."""


@nu.host(base=nu.lang.ScalarQuery)
def read_var() -> object:
    """The test contextvar as the running thread sees it."""
    return VAR.get("unset")


@nu.host(base=nu.lang.ScalarQuery)
def thread_name() -> object:
    """The name of the thread evaluating this."""
    return threading.current_thread().name


# --- queue and revoke -------------------------------------------------------------


@pytest.mark.parametrize("runner", ["sync", "async"])
def test_runs_past_the_limit_queue_and_revoke(runner, tmp_path):
    ran = tmp_path / "ran"
    seen, keep = keeper()
    tree = threads.pool(
        limit=1,
        grace=1.0,
        body=nu.let(
            lambda a, b: nu.Sequential(
                keep(POOL.status(a)),
                keep(POOL.status(b)),
                keep(POOL.revoke(b)),
                keep(POOL.revoke(b)),
                POOL.interrupt(a),
                keep(POOL.wait(a, 10)),
                keep(POOL.status(b)),
            ),
            a=POOL.dispatch(cooperative()),
            b=POOL.dispatch(Mark(str(ran), "ran")),
        ),
    )
    nu.run(tree) if runner == "sync" else nu.run_in_loop(tree)
    first, queued, revoked, again, a_end, b_end = seen
    assert first.state in ("pending", "running")
    assert queued.state == "pending"
    assert (revoked, again) == (True, False)
    assert (a_end.state, a_end.exit) == ("ended", "interrupted")
    assert (b_end.state, b_end.exit) == ("ended", "revoked")
    assert b_end.started_at is None
    assert not ran.exists()


def test_a_queued_run_runs_once_a_thread_frees_up(tmp_path):
    out = tmp_path / "out"
    seen, keep = keeper()
    nu.run(
        threads.pool(
            limit=1,
            body=nu.let(
                lambda a, b: nu.Sequential(keep(POOL.wait(a, 10)), keep(POOL.wait(b, 10))),
                a=POOL.dispatch(ok_body()),
                b=POOL.dispatch(Mark(str(out), "second")),
            ),
        )
    )
    assert [s.exit for s in seen] == ["ok", "ok"]
    assert seen[0].ended_at <= seen[1].started_at
    assert out.read_text() == "second"


def test_the_limit_runs_that_many_at_once(tmp_path):
    seen, keep = keeper()
    paths = [tmp_path / f"t{i}" for i in range(3)]
    bodies = [Mark(str(p), thread_name()) for p in paths]
    nu.run(
        threads.pool(
            name="wide",
            limit=3,
            body=nu.let(
                lambda a, b, c: nu.Sequential(*(keep(POOL.wait(h, 10)) for h in (a, b, c))),
                a=POOL.dispatch(nu.Sequential(nu.Delay(0.3), bodies[0])),
                b=POOL.dispatch(nu.Sequential(nu.Delay(0.3), bodies[1])),
                c=POOL.dispatch(nu.Sequential(nu.Delay(0.3), bodies[2])),
            ),
        )
    )
    assert [s.exit for s in seen] == ["ok"] * 3
    starts = sorted(s.started_at for s in seen)
    assert starts[-1] - starts[0] < 0.25, "all three ran side by side"
    names = {p.read_text() for p in paths}
    assert len(names) == 3
    assert all(n.startswith("nu:wide-t") for n in names)


# --- interrupt, both runners ---------------------------------------------------------


@pytest.mark.parametrize("runner", ["sync", "async"])
@pytest.mark.parametrize("body", [cooperative, polling], ids=["until_interrupted", "polling"])
def test_interrupt_ends_a_cooperative_body_under_both_runners(runner, body):
    seen, keep = keeper()
    tree = threads.pool(
        body=nu.let(
            lambda h: nu.Sequential(nu.Delay(0.2), POOL.interrupt(h), keep(POOL.wait(h, 10))),
            h=POOL.dispatch(body()),
        )
    )
    nu.run(tree) if runner == "sync" else nu.run_in_loop(tree)
    (status,) = seen
    assert (status.state, status.exit) == ("ended", "interrupted")
    assert status.interrupted_at is not None


def test_interrupt_on_a_queued_run_is_seen_when_it_starts():
    seen, keep = keeper()
    nu.run(
        threads.pool(
            limit=1,
            body=nu.let(
                lambda a, b: nu.Sequential(
                    POOL.interrupt(b),
                    POOL.interrupt(a),
                    keep(POOL.wait(a, 10)),
                    keep(POOL.wait(b, 10)),
                ),
                a=POOL.dispatch(cooperative()),
                b=POOL.dispatch(cooperative()),
            ),
        )
    )
    assert [s.exit for s in seen] == ["interrupted", "interrupted"]


def test_a_failing_body_is_kept_and_logged_never_raised(caplog):
    seen, keep = keeper()
    with caplog.at_level("WARNING", logger="nustd.pool.pools.threads"):
        nu.run(
            threads.pool(
                body=nu.let(lambda h: keep(POOL.wait(h, 10)), h=POOL.dispatch(nu.Div(1, 0)))
            )
        )
    (status,) = seen
    assert status.exit == "failed"
    assert isinstance(status.error, ZeroDivisionError)
    assert any("failed" in r.message for r in caplog.records)


# --- async-only refused --------------------------------------------------------------


def test_an_async_only_body_is_refused_at_dispatch():
    raced = nu.Race(threads.until_interrupted(), stubborn())
    with pytest.raises(Unsupported, match=r"async-only.*Race"):
        nu.run_in_loop(threads.pool(body=POOL.dispatch(raced)))
    with pytest.raises(Unsupported, match="async-only"):
        nu.run(threads.pool(body=POOL.dispatch(raced)))


# --- the loop is never blocked ----------------------------------------------------------


async def test_dispatch_never_blocks_the_loop():
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def now() -> object:
        return time.monotonic()

    # One thread, busy spinning; ten more dispatches queue behind it.
    await nu.arun(
        threads.pool(
            limit=1,
            grace=0.5,
            body=nu.let(
                lambda spin: nu.Sequential(
                    keep(now()),
                    *(POOL.dispatch(ok_body()) for _ in range(10)),
                    keep(now()),
                    nu.Delay(0.05),
                    keep(now()),
                    keep(POOL.wait(spin, 10)),
                ),
                spin=POOL.dispatch(Spin(1.0)),
            ),
        )
    )
    before, after_dispatch, after_delay, spin = seen
    assert after_dispatch - before < 0.5
    assert after_delay - after_dispatch < 0.5, "the loop kept turning while the thread spun"
    assert spin.exit == "ok"


async def test_wait_under_the_async_runner_awaits_without_a_thread():
    seen, keep = keeper()
    before = threading.active_count()
    await nu.arun(
        threads.pool(
            limit=1,
            body=nu.let(
                lambda h: nu.Sequential(nu.Delay(0.2), POOL.interrupt(h), keep(POOL.wait(h, 10))),
                h=POOL.dispatch(cooperative()),
            ),
        )
    )
    assert seen[0].exit == "interrupted"
    # The pool thread, plus no waiter threads.
    assert threading.active_count() <= before + 1


# --- context ------------------------------------------------------------------------


def test_the_dispatchers_contextvars_are_visible_in_the_thread(tmp_path):
    out = tmp_path / "var"
    token = VAR.set("from the dispatcher")
    try:
        nu.run(
            threads.pool(
                body=nu.let(lambda h: POOL.wait(h, 10), h=POOL.dispatch(Mark(str(out), read_var())))
            )
        )
    finally:
        VAR.reset(token)
    assert out.read_text() == "from the dispatcher"


def test_the_base_context_is_the_provide_site_never_the_dispatchers(tmp_path):
    outside, inside = tmp_path / "outside", tmp_path / "inside"
    waited, keep = keeper()
    seen = nu.FabricRef(Marker).exists()
    tree = nu.Provide(
        Marker,
        kwargs={"label": "outside"},
        body=threads.pool(
            body=nu.let(
                lambda a, b: nu.Sequential(keep(POOL.wait(a, 10)), keep(POOL.wait(b, 10))),
                a=POOL.dispatch(Mark(str(outside), seen)),
                b=nu.Provide(
                    CallerOnly,
                    body=POOL.dispatch(Mark(str(inside), nu.FabricRef(CallerOnly).exists())),
                ),
            ),
        ),
    )
    nu.run(tree)
    assert [w.exit for w in waited] == ["ok", "ok"]
    assert outside.read_text() == "True"
    assert inside.read_text() == "False"


@pytest.mark.parametrize("runner", ["sync", "async"])
def test_the_pools_ctx_is_seen_by_every_body(runner, tmp_path):
    paths = [tmp_path / "a", tmp_path / "b"]
    waited, keep = keeper()
    ctx = nu.Provide(Marker, kwargs={"label": "ctx"})
    tree = threads.pool(
        ctx=ctx,
        body=nu.let(
            lambda a, b: nu.Sequential(keep(POOL.wait(a, 10)), keep(POOL.wait(b, 10))),
            a=POOL.dispatch(Mark(str(paths[0]), nu.FabricRef(Marker).exists())),
            b=POOL.dispatch(Mark(str(paths[1]), nu.FabricRef(Marker).exists())),
        ),
    )
    nu.run(tree) if runner == "sync" else nu.run_in_loop(tree)
    assert [w.exit for w in waited] == ["ok", "ok"]
    assert [p.read_text() for p in paths] == ["True", "True"]


# --- held carriers -----------------------------------------------------------------


@pytest.mark.parametrize("runner", ["sync", "async"])
def test_a_held_carrier_runs_every_run_on_its_own_thread(runner):
    seen, keep = keeper()
    tree = threads.pool(
        name="own",
        body=nu.let(
            lambda c: nu.Sequential(
                keep(POOL.teleport(thread_name(), c)),
                keep(POOL.teleport(thread_name(), c)),
                keep(POOL.teleport(thread_name())),
            ),
            c=POOL.launch(),
        ),
    )
    nu.run(tree) if runner == "sync" else nu.run_in_loop(tree)
    first, again, placed = seen
    assert first == again and first.startswith("nu:own-c")
    assert placed.startswith("nu:own-t")


@nu.host(base=nu.lang.ScalarQuery)
def boom() -> object:
    raise ZeroDivisionError


class Broken(nu.Fabric):
    """A fabric whose setup fails, so a ctx providing it fails to enter."""

    def setup(self, ctx: object) -> None:
        raise RuntimeError("no session")


def test_a_ctx_that_fails_to_enter_fails_the_launch_init_failed():
    seen, keep = keeper()
    with pytest.raises(CarrierGone) as raised:
        nu.run(
            threads.pool(
                body=nu.Sequential(keep(POOL.at), POOL.launch(nu.Provide(Broken))),
            )
        )
    assert raised.value.cause == "init_failed"
    (pool,) = seen
    assert pool.carriers() == []


def test_a_held_carrier_keeps_its_runs_errors_and_serves_on():
    seen, keep = keeper()
    nu.run(
        threads.pool(
            body=nu.let(
                lambda c: nu.let(
                    lambda h: nu.Sequential(
                        keep(POOL.wait(h, 10)),
                        keep(POOL.teleport(nu.Add(1, 1), c)),
                        keep(POOL.status(c)),
                    ),
                    h=POOL.dispatch(boom(), c),
                ),
                c=POOL.launch(),
            )
        )
    )
    failed, value, carrier = seen
    assert failed.exit == "failed"
    assert value == 2
    assert carrier.state == "running"
    assert [rid for rid, _ in carrier.errors] == [failed.id]
    assert isinstance(carrier.errors[0][1], ZeroDivisionError)


@pytest.mark.parametrize("runner", ["sync", "async"])
def test_teleport_raises_what_the_body_raised(runner):
    tree = threads.pool(body=POOL.teleport(boom()))
    with pytest.raises(ZeroDivisionError):
        nu.run(tree) if runner == "sync" else nu.run_in_loop(tree)


def test_held_carriers_do_not_count_against_the_limit():
    seen, keep = keeper()
    nu.run(
        threads.pool(
            limit=1,
            body=nu.let(
                lambda c: nu.let(
                    lambda h: nu.Sequential(
                        keep(POOL.teleport(nu.Add(1, 1))),
                        POOL.interrupt(h),
                        keep(POOL.wait(h, 10)),
                    ),
                    h=POOL.dispatch(cooperative(), c),
                ),
                c=POOL.launch(),
            ),
        )
    )
    value, held = seen
    assert value == 2
    assert held.exit == "interrupted"


@nu.host(base=nu.lang.ScalarQuery)
def carrier_handle(handle: object) -> object:
    """The carrier handle a run handle's keys name."""
    return carrier_of(handle)  # type: ignore[arg-type]


def test_a_pool_placed_runs_carrier_ends_with_it():
    seen, keep = keeper()
    nu.run(
        threads.pool(
            body=nu.let(
                lambda h: nu.Sequential(
                    keep(POOL.wait(h, 10)),
                    keep(POOL.wait(carrier_handle(h), 10)),
                    keep(nu.Collect(POOL.carriers())),
                ),
                h=POOL.dispatch(ok_body()),
            )
        )
    )
    run, carrier, live = seen
    assert run.exit == "ok"
    assert (carrier.state, carrier.cause) == ("ended", "stopped")
    assert carrier.run is None and carrier.queued == ()
    assert list(live) == []


def test_dispatch_to_an_unknown_or_ended_carrier_is_refused():
    pool = threads.ThreadPool(name="gone")
    pool.setup(nu.lang.runtime.Context())
    try:
        carrier = pool.launch()
        with pytest.raises(UnknownHandle):
            pool.dispatch(ok_body(), CarrierHandle({**carrier, "carrier": "threads:x:c9"}))
        placed = pool.dispatch(ok_body())
        pool.wait(placed, 10)
        with pytest.raises(PoolError, match="placed by the pool"):  # not held
            pool.dispatch(ok_body(), carrier_of(placed))
    finally:
        pool.cleanup()
    assert pool.status(carrier).state == "ended"
    assert pool.status(carrier).cause == "stopped"
    with pytest.raises(PoolClosed):
        pool.dispatch(ok_body(), carrier)


def test_probe_reads_a_carrier_parent_died_when_the_owner_process_is_gone():
    handle = CarrierHandle(
        kind="threads",
        carrier="threads:x:c0",
        host=socket.gethostname(),
        owner_pid=_dead_pid(),
    )
    status = threads.ThreadPool.probe(handle)
    assert (status.state, status.cause) == ("ended", "parent_died")


def _dead_pid() -> int:
    """The pid of a process that has exited."""
    done = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
        [sys.executable, "-c", "import os; print(os.getpid())"],
        capture_output=True,
        text=True,
        check=True,
    )
    return int(done.stdout)


# --- strict ---------------------------------------------------------------------------


def test_strict_rejects_a_body_that_could_not_cross_a_process(tmp_path):
    out = tmp_path / "out"
    body = Mark(str(out), nu.Literal(threading.Lock()))
    nu.run(threads.pool(body=nu.let(lambda h: POOL.wait(h, 10), h=POOL.dispatch(body))))
    assert out.exists()
    out.unlink()
    with pytest.raises(Exception, match=r"(?i)pickle|lock"):
        nu.run(threads.pool(strict=True, body=POOL.dispatch(body)))
    assert not out.exists()


# --- stop: cooperative ------------------------------------------------------------------


def _deaf(seconds: float) -> nu.Nu:
    """Deaf to interrupts for ``seconds``, in sync code: a stop can only wait for it."""
    return nu.Delay(seconds)


def test_stop_a_cooperative_run_ends_it_stopped():
    pool = threads.ThreadPool(name="stop-run")
    pool.setup(nu.lang.runtime.Context())
    try:
        run = pool.dispatch(cooperative())
        time.sleep(0.2)
        assert pool.stop(run, 2.0).exit == "stopped"
    finally:
        pool.cleanup()


def test_stop_returns_a_deaf_placed_run_still_stopping_and_never_says_ended_early():
    """Nothing to escalate to: the run stays ``stopping`` until its body ends, and holds its slot."""
    pool = threads.ThreadPool(name="stop-deaf", limit=1)
    pool.setup(nu.lang.runtime.Context())
    try:
        deaf = pool.dispatch(_deaf(1.5))
        time.sleep(0.2)
        nxt = pool.dispatch(ok_body())
        status = pool.stop(deaf, 0.3)
        assert (status.state, status.exit) == ("stopping", None)
        assert pool.status(carrier_of(deaf)).state == "running"
        assert pool.status(nxt).state == "pending"  # the stuck thread still counts
        ended = pool.wait(deaf, 5)
        assert (ended.state, ended.exit) == ("ended", "stopped")
        assert ended.ended_at - ended.started_at >= 1.4  # ended when its body did
        assert pool.wait(nxt, 5).exit == "ok"
    finally:
        pool.cleanup()


def test_stop_a_held_carrier_revokes_its_queue_and_tears_its_ctx_down():
    pool = threads.ThreadPool(name="stop-held")
    pool.setup(nu.lang.runtime.Context())
    try:
        c = pool.launch()
        a = pool.dispatch(cooperative(), c)
        b = pool.dispatch(ok_body(), c)
        time.sleep(0.2)
        status = pool.stop(c, 2.0)
        assert (status.state, status.cause) == ("ended", "stopped")
        assert pool.status(a).exit == "stopped"
        assert pool.status(b).exit == "revoked"
        assert pool.carriers() == []
        with pytest.raises(CarrierGone):
            pool.dispatch(ok_body(), c)
    finally:
        pool.cleanup()


def test_stop_a_held_carrier_with_a_deaf_run_keeps_it_stopping_until_the_run_ends():
    pool = threads.ThreadPool(name="stop-held-deaf")
    pool.setup(nu.lang.runtime.Context())
    try:
        c = pool.launch()
        a = pool.dispatch(_deaf(1.5), c)
        time.sleep(0.2)
        start = time.monotonic()
        status = pool.stop(c, 0.3)
        assert time.monotonic() - start < 1.0
        assert (status.state, status.cause) == ("stopping", None)
        assert pool.status(a).state == "stopping"
        assert pool.carriers() == [c]  # still up: its thread still runs
        assert pool.wait(c, 5).cause == "stopped"
        assert pool.status(a).exit == "stopped"
    finally:
        pool.cleanup()


class Gate:
    """A deaf body a test holds open: ``inside`` is set once it runs, it ends when ``go`` is set."""

    def __init__(self) -> None:
        self.inside = threading.Event()
        self.go = threading.Event()

    def body(self) -> nu.Nu:
        @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
        def held() -> None:
            self.inside.set()
            self.go.wait(20)

        return held()


def _teleporting(pool, term, carrier) -> tuple[threading.Thread, list]:
    """Teleport on another thread; its value or what it raised lands in the list."""
    out: list = []

    def go() -> None:
        try:
            out.append(pool.teleport(term, carrier))
        except BaseException as exc:
            out.append(exc)

    thread = threading.Thread(target=go, daemon=True)
    thread.start()
    return thread, out


def _queued_teleport(pool, carrier) -> tuple[threading.Thread, list]:
    """A teleport whose run waits on ``carrier`` behind the run it is busy with."""
    thread, out = _teleporting(pool, ok_body(), carrier)
    deadline = time.monotonic() + 10
    while not pool.status(carrier).queued and time.monotonic() < deadline:
        time.sleep(0.005)
    assert pool.status(carrier).queued
    return thread, out


def test_a_stopping_held_carrier_refuses_dispatch_and_teleport():
    """Asked to stop, it takes no more runs, also while a deaf body keeps it ``stopping``."""
    pool = threads.ThreadPool(name="stop-held-refuse")
    pool.setup(nu.lang.runtime.Context())
    gate = Gate()
    try:
        c = pool.launch()
        pool.dispatch(gate.body(), c)
        assert gate.inside.wait(10)
        assert pool.stop(c, 0).state == "stopping"
        with pytest.raises(CarrierGone) as raised:
            pool.dispatch(ok_body(), c)
        assert raised.value.cause == "stopped"
        assert raised.value.handle == c
        thread, out = _teleporting(pool, ok_body(), c)
        thread.join(5)  # refused at once, not queued behind the deaf body
        assert not thread.is_alive()
        assert isinstance(out[0], CarrierGone)
        assert out[0].cause == "stopped"
        assert pool.status(c).queued == ()
    finally:
        gate.go.set()
        pool.cleanup()


@pytest.mark.parametrize("by", ["stop", "revoke", "close"])
def test_a_teleport_whose_queued_run_is_revoked_raises_carrier_gone_stopped(by):
    """Its run ends before its carrier does (still up behind a deaf body): the cause is still set."""
    pool = threads.ThreadPool(name=f"revoked-{by}", grace=0.2)
    pool.setup(nu.lang.runtime.Context())
    gate = Gate()
    try:
        c = pool.launch()
        pool.dispatch(gate.body(), c)
        assert gate.inside.wait(10)
        thread, out = _queued_teleport(pool, c)
        if by == "stop":
            assert pool.stop(c, 0).state == "stopping"
        elif by == "revoke":
            assert pool.revoke(pool.status(c).queued[0])
        else:
            pool.cleanup()
        thread.join(10)
        (exc,) = out
        assert isinstance(exc, CarrierGone)
        assert exc.cause == "stopped"
    finally:
        gate.go.set()
        pool.cleanup()


def test_a_teleport_lost_to_a_ctx_that_fails_to_enter_raises_carrier_gone_init_failed(monkeypatch):
    """Also when the teleport wakes before its carrier's end is through."""
    pool = threads.ThreadPool(name="lost-init", ctx=nu.Provide(Broken))
    pool.setup(nu.lang.runtime.Context())
    end_carrier, told = pool._end_carrier, threading.Event()

    def late_end(carrier, cause):
        told.wait(10)  # the teleport, woken by its run's end, reads the carrier first
        end_carrier(carrier, cause)

    monkeypatch.setattr(pool, "_end_carrier", late_end)
    try:
        with pytest.raises(CarrierGone) as raised:
            pool.teleport(ok_body())
        told.set()
        assert raised.value.cause == "init_failed"
        lost = pool.dispatch(ok_body())
        status = pool.wait(lost, 10)
        assert status.exit == "lost"
        assert isinstance(status.error, RuntimeError)  # what the ctx raised stays on the run
    finally:
        pool.cleanup()


def test_only_the_close_lets_go_of_a_run_still_going_as_lost(caplog):
    pool = threads.ThreadPool(name="close-deaf", grace=0.3)
    pool.setup(nu.lang.runtime.Context())
    deaf = pool.dispatch(_deaf(3.0))
    time.sleep(0.2)
    assert pool.stop(deaf, 0.2).state == "stopping"
    pool.cleanup()
    assert pool.status(deaf).exit == "lost"
    assert "abandoned" in caplog.text


async def test_astop_waits_on_the_loop():
    pool = threads.ThreadPool(name="astop")
    await pool.asetup(nu.lang.runtime.Context())
    try:
        c = await pool.alaunch()
        run = await pool.adispatch(cooperative(), c)
        await asyncio.sleep(0.2)
        assert (await pool.astop(run, 2.0)).exit == "stopped"
        assert (await pool.astop(c, 2.0)).cause == "stopped"
    finally:
        await pool.acleanup()


# --- waits and closes that are cut short --------------------------------------------------

GATES: dict[str, threading.Event] = {}


def gate(name: str) -> threading.Event:
    return GATES.setdefault(name, threading.Event())


class Gated(nu.Fabric):
    """A fabric whose setup and cleanup each wait for the test to let them through."""

    def __init__(self, key: str) -> None:
        self.key = key

    def setup(self, ctx: object) -> None:
        gate(self.key + ":entering").set()
        gate(self.key + ":enter").wait(20)

    def cleanup(self) -> None:
        gate(self.key + ":leaving").set()
        gate(self.key + ":leave").wait(20)


def gated(key: str) -> nu.Provide:
    return nu.Provide(Gated, kwargs={"key": key})


@nu.host(base=nu.lang.ScalarQuery)
def stuck(key: object) -> object:
    """A body deaf to interrupts: says it runs, then waits for the test to let it go."""
    gate(f"{key}:running").set()
    gate(f"{key}:go").wait(20)
    return None


def _loop_futures() -> int:
    gc.collect()
    return sum(isinstance(o, asyncio.Future) and not o.done() for o in gc.get_objects())


async def test_async_carrier_waits_that_time_out_leave_nothing_behind():
    pool = threads.ThreadPool(name="poll", grace=0.1)
    await pool.asetup(nu.lang.runtime.Context())
    try:
        c = await pool.alaunch()
        await pool.adispatch(stuck("poll"), c)
        before = _loop_futures()
        for _ in range(20):
            assert (await pool.await_exit(c, 0.001)).state == "running"
        for _ in range(20):
            assert (await pool.astop(c, 0.001)).state == "stopping"
        assert _loop_futures() == before  # nothing kept on the carrier per wait
        gate("poll:go").set()
        assert (await pool.await_exit(c, 5)).cause == "stopped"  # the waits left its end intact
    finally:
        gate("poll:go").set()
        await pool.acleanup()


def _join(prefix: str) -> None:
    for thread in threading.enumerate():
        if thread.name.startswith(prefix):
            thread.join(5)
            assert not thread.is_alive()


def test_a_carrier_abandoned_while_its_ctx_enters_stays_ended():
    pool = threads.ThreadPool(name="late", grace=0.1, ctx=gated("late"))
    pool.setup(nu.lang.runtime.Context())
    run = pool.dispatch(ok_body())
    assert gate("late:entering").wait(10)
    pool.cleanup()  # the ctx is still entering: abandoned
    first = pool.status(carrier_of(run))
    try:
        assert (pool.status(run).exit, first.state) == ("lost", "ended")
        gate("late:enter").set()
        assert gate("late:leaving").wait(10)  # entered late, now coming down
        assert pool.status(carrier_of(run)).state == "ended"
    finally:
        gate("late:enter").set()
        gate("late:leave").set()
    _join("nu:late-")
    assert pool.status(carrier_of(run)) == first  # ended once


def test_a_held_carrier_abandoned_while_its_ctx_enters_stays_ended():
    pool = threads.ThreadPool(name="late-held", grace=0.1)
    pool.setup(nu.lang.runtime.Context())
    errors: list[BaseException] = []

    def launch() -> None:
        try:
            pool.launch(gated("late-held"))
        except BaseException as exc:
            errors.append(exc)

    launcher = threading.Thread(target=launch, daemon=True)
    launcher.start()
    try:
        assert gate("late-held:entering").wait(10)
        with pool._lock:  # the launch registers its carrier under the lock it started the thread in
            (carrier,) = pool._carriers.live()
        pool.cleanup()
        launcher.join(5)
        assert isinstance(errors[0], CarrierGone)
        first = pool.status(carrier.handle)
        gate("late-held:enter").set()
        assert gate("late-held:leaving").wait(10)
        assert pool.carriers() == []
        assert pool.status(carrier.handle).state == "ended"
    finally:
        gate("late-held:enter").set()
        gate("late-held:leave").set()
    _join("nu:late-held-")
    assert pool.status(carrier.handle) == first


async def test_a_cancelled_aclose_still_records_what_it_left():
    pool = threads.ThreadPool(name="cut", grace=30.0)
    await pool.asetup(nu.lang.runtime.Context())
    try:
        c = await pool.alaunch()
        run = await pool.adispatch(stuck("cut"), c)
        assert await asyncio.to_thread(gate("cut:running").wait, 10)
        closing = asyncio.ensure_future(pool.acleanup())
        await asyncio.sleep(0)  # the close is in its wait
        closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        assert pool.status(run).exit == "lost"
        assert pool.status(c).state == "ended"
    finally:
        gate("cut:go").set()


class Cut(Flag):
    """A carrier's end whose wait is hit by Ctrl+C."""

    __slots__ = ()

    def wait(self, timeout: float | None = None) -> bool:
        raise KeyboardInterrupt


def test_a_close_cut_by_ctrl_c_still_records_what_it_left():
    pool = threads.ThreadPool(name="cut-sync", grace=30.0)
    pool.setup(nu.lang.runtime.Context())
    try:
        c = pool.launch()
        run = pool.dispatch(stuck("cut-sync"), c)
        assert gate("cut-sync:running").wait(10)
        pool._carrier(c).gone = Cut()
        with pytest.raises(KeyboardInterrupt):
            pool.cleanup()
        assert pool.status(run).exit == "lost"
        assert pool.status(c).state == "ended"
    finally:
        gate("cut-sync:go").set()


# --- waits cut short ----------------------------------------------------------------------


@pytest.mark.parametrize("exit_", ["interrupted", "revoked"])
def test_a_sync_teleport_cut_by_ctrl_c_ends_its_run(monkeypatch, exit_):
    """As the async twin on a cancel: a started run is interrupted, a pending one never starts."""
    pool = threads.ThreadPool(name="cut", limit=1)
    pool.setup(nu.lang.runtime.Context())
    started = threading.Event()
    runs: list = []

    @nu.host(base=nu.lang.ScalarAction)
    def mark() -> None:
        started.set()

    def cut(record: RunRecord, timeout: float | None = None) -> object:
        """The teleport's wait on its run's record: a Ctrl+C once a body runs."""
        runs.append(record.handle)
        assert started.wait(10)
        raise KeyboardInterrupt

    body = nu.Sequential(mark(), cooperative())
    try:
        if exit_ == "revoked":
            pool.dispatch(body)  # holds the only thread, so the teleport's run stays pending
            assert started.wait(10)
        monkeypatch.setattr(pool._book, "wait", cut)
        with pytest.raises(KeyboardInterrupt):
            pool.teleport(body)
        monkeypatch.undo()
        (run,) = runs
        assert pool.wait(run, 5).exit == exit_
    finally:
        pool.cleanup()


LAUNCH_GATES: dict[str, threading.Event] = {}


def launch_gate(name: str) -> threading.Event:
    return LAUNCH_GATES.setdefault(name, threading.Event())


class LaunchGated(nu.Fabric):
    """A fabric whose setup says it began, then waits to be let in; its cleanup says it ran."""

    def __init__(self, key: str) -> None:
        self.key = key

    def setup(self, ctx: object) -> None:
        launch_gate(self.key + ":entering").set()
        launch_gate(self.key + ":enter").wait(20)

    def cleanup(self) -> None:
        launch_gate(self.key + ":left").set()


def _ends_unheld(pool: threads.ThreadPool, key: str) -> None:
    """The carrier whose launch was cut comes up, takes nothing, tears its ctx down and ends."""
    (carrier,) = pool._carriers.held()
    launch_gate(key + ":enter").set()
    assert carrier.gone.wait(5)
    assert carrier.cause == "stopped"
    assert launch_gate(key + ":left").is_set()
    assert pool.carriers() == []


async def test_a_cancelled_alaunch_leaves_no_carrier():
    """Nobody got its handle, so the carrier that comes up after ends, as on mp."""
    pool = threads.ThreadPool(name="orphan")
    await pool.asetup(nu.lang.runtime.Context())
    try:
        launch = asyncio.ensure_future(pool.alaunch(nu.Provide(LaunchGated, kwargs={"key": "a"})))
        assert await asyncio.to_thread(launch_gate("a:entering").wait, 10)
        launch.cancel()
        with pytest.raises(asyncio.CancelledError):
            await launch
        await asyncio.to_thread(_ends_unheld, pool, "a")
    finally:
        launch_gate("a:enter").set()
        await pool.acleanup()


def test_a_launch_cut_by_ctrl_c_leaves_no_carrier(monkeypatch):
    pool = threads.ThreadPool(name="orphan")
    pool.setup(nu.lang.runtime.Context())
    provision = pool._provision

    class Cut(concurrent.futures.Future):
        """The launch's wait: a Ctrl+C while the ctx enters."""

        def result(self, timeout: float | None = None) -> object:
            assert launch_gate("s:entering").wait(10)
            raise KeyboardInterrupt

    def cut(ctx: object) -> object:
        carrier = provision(ctx)
        carrier.ready = Cut()
        return carrier

    try:
        monkeypatch.setattr(pool, "_provision", cut)
        with pytest.raises(KeyboardInterrupt):
            pool.launch(nu.Provide(LaunchGated, kwargs={"key": "s"}))
        _ends_unheld(pool, "s")
    finally:
        launch_gate("s:enter").set()
        pool.cleanup()


# --- missing verbs ------------------------------------------------------------------------


@pytest.mark.parametrize("verb", ["cancel", "kill"])
def test_missing_verbs_raise_through_the_facade_and_the_module_ops(verb):
    handle = nu.Literal({"kind": "threads", "run": "threads:x:r0", "carrier": "threads:x:c0"})
    with pytest.raises(Unsupported):
        getattr(POOL, verb)(handle)
    with pytest.raises(Unsupported):
        getattr(threads, verb)(handle)


def test_capabilities():
    assert threads.Pool.capabilities == frozenset({"revoke", "interrupt", "stop", "sync"})
    assert threads.Pool.kind == "threads"
    assert threads.Pool.fabric is threads.ThreadPool


def test_facade_op_and_atom_build_equal_terms():
    body = nu.Add(1, 1)
    assert nu.tree.equal(POOL.dispatch(body), threads.dispatch(body))
    inner = nu.tree.children(threads.dispatch(body))[0]
    assert nu.tree.equal(inner, protocol.Dispatch(threads.ThreadPoolRef(), body))
    tagged = nu.tree.children(threads.Pool("io").revoke(1))[0]
    assert nu.tree.equal(tagged, protocol.Revoke(threads.ThreadPoolRef("io"), 1))


def test_dispatch_on_a_closed_pool_is_refused():
    pool = threads.ThreadPool(name="closed")
    pool.setup(nu.lang.runtime.Context())
    pool.cleanup()
    with pytest.raises(PoolClosed):
        pool.dispatch(ok_body())


def test_another_pools_handle_is_unknown_to_interrupt_and_wait():
    one, two = threads.ThreadPool(), threads.ThreadPool()
    for p in (one, two):
        p.setup(nu.lang.runtime.Context())
    try:
        handle = one.dispatch(ok_body())
        with pytest.raises(UnknownHandle):
            two.interrupt(handle)
        with pytest.raises(UnknownHandle):
            two.wait(handle, 1)
        # status falls back to probe: the owner (this process) is alive, so it cannot say.
        with pytest.raises(UnknownHandle):
            two.status(handle)
        assert one.wait(handle, 10).exit == "ok"
    finally:
        one.cleanup()
        two.cleanup()


def test_probe_reads_lost_when_the_owner_process_is_gone():
    pool = threads.ThreadPool()
    pool.setup(nu.lang.runtime.Context())
    try:
        handle = RunHandle({**pool.dispatch(ok_body()), "owner": "gone", "owner_pid": _dead_pid()})
        status = threads.ThreadPool.probe(handle)
        assert (status.state, status.exit) == ("ended", "lost")
        assert pool.status(handle).exit == "lost"
    finally:
        pool.cleanup()


# --- a thread the OS refuses to start ---------------------------------------------------------


@pytest.fixture
def no_new_thread(monkeypatch):
    """The next pool thread start fails as the OS does at its thread limit."""
    real = threading.Thread.start
    left = [1]

    def start(self):
        if self.name.startswith("nu:") and left[0] > 0:
            left[0] -= 1
            msg = "can't start new thread"
            raise RuntimeError(msg)
        return real(self)

    monkeypatch.setattr(threading.Thread, "start", start)


@pytest.mark.parametrize("limit", [1, 2])
def test_a_thread_that_fails_to_start_leaves_no_run_and_costs_no_slot(no_new_thread, limit):
    pool = threads.ThreadPool(name="no-thread", limit=limit, grace=0.5)
    pool.setup(nu.lang.runtime.Context())
    try:
        with pytest.raises(RuntimeError, match="can't start new thread"):
            pool.dispatch(ok_body())
        # The caller holds no handle, so nothing may be left to run later.
        assert pool._book.live() == []
        assert pool._carriers.live() == []
        # Threads start again: every slot of the limit still serves.
        held = [pool.dispatch(cooperative()) for _ in range(limit - 1)]
        assert pool.wait(pool.dispatch(ok_body()), 10).exit == "ok"
        for run in held:
            pool.interrupt(run)
            assert pool.wait(run, 10).exit == "interrupted"
    finally:
        pool.cleanup()


def test_a_launch_whose_thread_fails_to_start_leaves_no_carrier(no_new_thread):
    pool = threads.ThreadPool(name="no-thread-held", grace=5.0)
    pool.setup(nu.lang.runtime.Context())
    try:
        with pytest.raises(RuntimeError, match="can't start new thread"):
            pool.launch()
        assert pool._carriers.live() == []
        assert pool.wait(pool.dispatch(ok_body(), pool.launch()), 10).exit == "ok"
    finally:
        pool.cleanup()


# --- close ---------------------------------------------------------------------------------


_STUCK = textwrap.dedent(
    """
    import json, time
    import nu
    from nustd.pool.pools import threads
    from _support.pool_bodies import Spin, cooperative
    POOL = threads.Pool()
    seen = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value):
        seen.append(value)

    start = time.monotonic()
    nu.run(threads.pool(grace=0.5, body=nu.Sequential(
        keep(POOL.at), keep(POOL.dispatch(Spin(60))), keep(POOL.dispatch(cooperative())), nu.Delay(0.2))))
    closed = time.monotonic() - start
    pool, stuck, polite = seen
    print(json.dumps({
        "closed": closed,
        "stuck": pool.status(stuck).exit,
        "polite": pool.status(polite).exit,
        "threads": [t.name for t in __import__("threading").enumerate() if t.daemon],
    }), flush=True)
    """
)


def test_close_abandons_a_stuck_body_by_grace_and_the_interpreter_still_exits(tmp_path):
    start = time.monotonic()
    done = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
        [sys.executable, "-c", _STUCK],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
        env={**os.environ, "PYTHONPATH": _support_path()},
    )
    took = time.monotonic() - start
    report = json.loads(done.stdout.strip().splitlines()[-1])
    assert report["closed"] < 0.2 + 0.5 + 1.0
    assert report["stuck"] == "lost"
    assert report["polite"] == "interrupted"
    assert any(name.startswith("nu:nu-t") for name in report["threads"]), "left as a daemon"
    assert took < 20, "the stuck daemon thread did not hold up the exit (Spin runs 60 s)"
    assert "abandoned" in done.stderr


def _support_path() -> str:
    return str(Path(_support.__file__).parent.parent)


async def test_a_teleport_keeps_its_value_when_history_drops_its_run():
    """More runs end than the history keeps while a teleport waits: it still yields its own value."""
    pool = threads.ThreadPool(name="kept", limit=4)
    await pool.asetup(nu.lang.runtime.Context())
    pool._book._kept = pool._carriers._kept = 2
    try:
        calls = [asyncio.ensure_future(pool.ateleport(nu.Add(i, 1))) for i in range(20)]
        await asyncio.sleep(0)  # every call has queued its run and waits for it
        deadline = time.monotonic() + 30
        while pool._book.live() and time.monotonic() < deadline:
            time.sleep(0.01)  # the loop is held while every body ends
        assert await asyncio.gather(*calls, return_exceptions=True) == list(range(1, 21))
        assert len(pool._book._ended) == 2  # the history bound still holds
    finally:
        await pool.acleanup()


async def test_a_teleport_cancelled_after_history_drops_its_run_is_cancelled():
    """A cancel landing once the run ended and left the history is still a plain cancel."""
    pool = threads.ThreadPool(name="kept", limit=4)
    await pool.asetup(nu.lang.runtime.Context())
    pool._book._kept = pool._carriers._kept = 2
    try:
        waiting = asyncio.ensure_future(pool.ateleport(nu.Add(1, 1)))
        await asyncio.sleep(0)  # its run is queued and it waits
        for i in range(5):
            pool.dispatch(nu.Add(i, 1))
        deadline = time.monotonic() + 10
        while pool._book.live() and time.monotonic() < deadline:
            time.sleep(0.01)  # the loop held: every run ends, the first drops from history
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
    finally:
        await pool.acleanup()
