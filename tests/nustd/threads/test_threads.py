"""``nustd.threads``: what the thread executor adds over the conformance suite.

Queueing past ``max_workers`` and revoking from the queue, both runners,
the refusal of async-only bodies, a dispatch that never blocks the loop,
the dispatcher's contextvars in the thread, the provide-site base Context
and ``init``, ``strict``, the verbs it lacks, and a close that abandons a
stuck body by ``grace`` without holding up the interpreter's exit.
"""

from __future__ import annotations

import contextvars
import json
import os
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import _support
import pytest
from _support.executor_bodies import Mark, Marker, Spin, cooperative, ok_body, polling, stubborn

import nu
from nustd import threads
from nustd.executor import ExecutorClosed, UnknownHandle, Unsupported


pytestmark = pytest.mark.timeout(60)

EX = threads.Executor()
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
def test_tasks_past_max_workers_queue_and_revoke(runner, tmp_path):
    ran = tmp_path / "ran"
    seen, keep = keeper()
    tree = threads.pool(
        max_workers=1,
        grace=1.0,
        body=nu.let(
            lambda a, b: nu.Sequential(
                keep(EX.status(a)),
                keep(EX.status(b)),
                keep(EX.revoke(b)),
                keep(EX.revoke(b)),
                EX.interrupt(a),
                keep(EX.wait(a, 10)),
                keep(EX.status(b)),
            ),
            a=EX.dispatch(cooperative()),
            b=EX.dispatch(Mark(str(ran), "ran")),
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


def test_a_queued_task_runs_once_a_thread_frees_up(tmp_path):
    out = tmp_path / "out"
    seen, keep = keeper()
    nu.run(
        threads.pool(
            max_workers=1,
            body=nu.let(
                lambda a, b: nu.Sequential(keep(EX.wait(a, 10)), keep(EX.wait(b, 10))),
                a=EX.dispatch(ok_body()),
                b=EX.dispatch(Mark(str(out), "second")),
            ),
        )
    )
    assert [s.exit for s in seen] == ["ok", "ok"]
    assert seen[0].ended_at <= seen[1].started_at
    assert out.read_text() == "second"


def test_max_workers_runs_that_many_at_once(tmp_path):
    seen, keep = keeper()
    paths = [tmp_path / f"t{i}" for i in range(3)]
    bodies = [Mark(str(p), thread_name()) for p in paths]
    nu.run(
        threads.pool(
            name="wide",
            max_workers=3,
            body=nu.let(
                lambda a, b, c: nu.Sequential(*(keep(EX.wait(h, 10)) for h in (a, b, c))),
                a=EX.dispatch(nu.Sequential(nu.Delay(0.3), bodies[0])),
                b=EX.dispatch(nu.Sequential(nu.Delay(0.3), bodies[1])),
                c=EX.dispatch(nu.Sequential(nu.Delay(0.3), bodies[2])),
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
            lambda h: nu.Sequential(nu.Delay(0.2), EX.interrupt(h), keep(EX.wait(h, 10))),
            h=EX.dispatch(body()),
        )
    )
    nu.run(tree) if runner == "sync" else nu.run_in_loop(tree)
    (status,) = seen
    assert (status.state, status.exit) == ("ended", "interrupted")
    assert status.interrupted_at is not None


def test_interrupt_on_a_queued_task_is_seen_when_it_starts():
    seen, keep = keeper()
    nu.run(
        threads.pool(
            max_workers=1,
            body=nu.let(
                lambda a, b: nu.Sequential(
                    EX.interrupt(b), EX.interrupt(a), keep(EX.wait(a, 10)), keep(EX.wait(b, 10))
                ),
                a=EX.dispatch(cooperative()),
                b=EX.dispatch(cooperative()),
            ),
        )
    )
    assert [s.exit for s in seen] == ["interrupted", "interrupted"]


def test_a_failing_body_is_kept_and_logged_never_raised(caplog):
    seen, keep = keeper()
    with caplog.at_level("WARNING", logger="nustd.threads"):
        nu.run(
            threads.pool(body=nu.let(lambda h: keep(EX.wait(h, 10)), h=EX.dispatch(nu.Div(1, 0))))
        )
    (status,) = seen
    assert status.exit == "failed"
    assert isinstance(status.error, ZeroDivisionError)
    assert any("failed" in r.message for r in caplog.records)


# --- async-only refused --------------------------------------------------------------


def test_an_async_only_body_is_refused_at_dispatch():
    raced = nu.Race(threads.until_interrupted(), stubborn())
    with pytest.raises(Unsupported, match=r"async-only.*Race"):
        nu.run_in_loop(threads.pool(body=EX.dispatch(raced)))
    with pytest.raises(Unsupported, match="async-only"):
        nu.run(threads.pool(body=EX.dispatch(raced)))


# --- the loop is never blocked ----------------------------------------------------------


async def test_dispatch_never_blocks_the_loop():
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def now() -> object:
        return time.monotonic()

    # One thread, busy spinning; ten more dispatches queue behind it.
    await nu.arun(
        threads.pool(
            max_workers=1,
            grace=0.5,
            body=nu.let(
                lambda spin: nu.Sequential(
                    keep(now()),
                    *(EX.dispatch(ok_body()) for _ in range(10)),
                    keep(now()),
                    nu.Delay(0.05),
                    keep(now()),
                    keep(EX.wait(spin, 10)),
                ),
                spin=EX.dispatch(Spin(1.0)),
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
            max_workers=1,
            body=nu.let(
                lambda h: nu.Sequential(nu.Delay(0.2), EX.interrupt(h), keep(EX.wait(h, 10))),
                h=EX.dispatch(cooperative()),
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
                body=nu.let(lambda h: EX.wait(h, 10), h=EX.dispatch(Mark(str(out), read_var())))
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
                lambda a, b: nu.Sequential(keep(EX.wait(a, 10)), keep(EX.wait(b, 10))),
                a=EX.dispatch(Mark(str(outside), seen)),
                b=nu.Provide(
                    CallerOnly,
                    body=EX.dispatch(Mark(str(inside), nu.FabricRef(CallerOnly).exists())),
                ),
            ),
        ),
    )
    nu.run(tree)
    assert [w.exit for w in waited] == ["ok", "ok"]
    assert outside.read_text() == "True"
    assert inside.read_text() == "False"


@pytest.mark.parametrize("runner", ["sync", "async"])
def test_init_is_entered_once_and_seen_by_every_body(runner, tmp_path):
    paths = [tmp_path / "a", tmp_path / "b"]
    waited, keep = keeper()
    init = nu.Provide(Marker, kwargs={"label": "init"})
    tree = threads.pool(
        init=init,
        body=nu.let(
            lambda a, b: nu.Sequential(keep(EX.wait(a, 10)), keep(EX.wait(b, 10))),
            a=EX.dispatch(Mark(str(paths[0]), nu.FabricRef(Marker).exists())),
            b=EX.dispatch(Mark(str(paths[1]), nu.FabricRef(Marker).exists())),
        ),
    )
    nu.run(tree) if runner == "sync" else nu.run_in_loop(tree)
    assert [w.exit for w in waited] == ["ok", "ok"]
    assert [p.read_text() for p in paths] == ["True", "True"]


# --- strict ---------------------------------------------------------------------------


def test_strict_rejects_a_body_that_could_not_cross_a_process(tmp_path):
    out = tmp_path / "out"
    body = Mark(str(out), nu.Literal(threading.Lock()))
    nu.run(threads.pool(body=nu.let(lambda h: EX.wait(h, 10), h=EX.dispatch(body))))
    assert out.exists()
    out.unlink()
    with pytest.raises(Exception, match=r"(?i)pickle|lock"):
        nu.run(threads.pool(strict=True, body=EX.dispatch(body)))
    assert not out.exists()


# --- missing verbs ------------------------------------------------------------------------


@pytest.mark.parametrize("verb", ["cancel", "stop", "kill", "launch", "workers", "teleport"])
def test_missing_verbs_raise_through_the_facade_and_the_module_ops(verb):
    handle = nu.Literal({"kind": "threads", "level": "task", "id": "threads:x:t0"})
    args = () if verb in ("launch", "workers") else (handle,)
    with pytest.raises(Unsupported):
        getattr(EX, verb)(*args)
    with pytest.raises(Unsupported):
        getattr(threads, verb)(*args)


def test_capabilities():
    assert threads.Executor.capabilities == frozenset({"revoke", "interrupt", "sync"})
    assert threads.Executor.kind == "threads"
    assert threads.Executor.fabric is threads.ThreadPool


def test_facade_op_and_atom_build_equal_terms():
    body = nu.Add(1, 1)
    assert nu.tree.equal(EX.dispatch(body), threads.dispatch(body))
    inner = nu.tree.children(threads.dispatch(body))[0]
    assert nu.tree.equal(inner, threads.Dispatch(threads.ThreadPoolRef(), body))
    tagged = nu.tree.children(threads.Executor("io").revoke(1))[0]
    assert nu.tree.equal(tagged, threads.Revoke(threads.ThreadPoolRef("io"), 1))


def test_dispatch_on_a_closed_pool_is_refused():
    pool = threads.ThreadPool(name="closed")
    pool.setup(nu.lang.runtime.Context())
    pool.cleanup()
    with pytest.raises(ExecutorClosed):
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
    done = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
        [sys.executable, "-c", "import os; print(os.getpid())"],
        capture_output=True,
        text=True,
        check=True,
    )
    pool = threads.ThreadPool()
    pool.setup(nu.lang.runtime.Context())
    try:
        handle = {**pool.dispatch(ok_body()), "owner": "gone", "owner_pid": int(done.stdout)}
        status = threads.ThreadPool.probe(handle)
        assert (status.state, status.exit) == ("ended", "lost")
        assert pool.status(handle).exit == "lost"
    finally:
        pool.cleanup()


# --- close ---------------------------------------------------------------------------------


_STUCK = textwrap.dedent(
    """
    import json, time
    import nu
    from nustd import threads
    from _support.executor_bodies import Spin, cooperative
    EX = threads.Executor()
    seen = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value):
        seen.append(value)

    start = time.monotonic()
    nu.run(threads.pool(grace=0.5, body=nu.Sequential(
        keep(EX.at), keep(EX.dispatch(Spin(60))), keep(EX.dispatch(cooperative())), nu.Delay(0.2))))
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
