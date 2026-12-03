"""``nustd.mp`` on the executor protocol: handles, owned workers, probe and reap, the protocol names."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import textwrap
import time

import pytest
from _support.executor_bodies import Spin, cooperative, ok_body
from _support.pool_workers import RESIDENT, Die

import nu
from nustd import executor, mp
from nustd.executor import Cancelled, ExecutorClosed, UnknownHandle, worker_of
from nustd.mp import PoolRef, StatusRecord, WorkerPool
from nustd.mp.resources import _proc_start


pytestmark = [pytest.mark.slow, pytest.mark.timeout(120)]


@pytest.fixture
def pool():
    p = WorkerPool(name="nu-test-executor", grace=2.0)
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


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# --- the surface -----------------------------------------------------------------


def test_the_facade_the_ops_and_the_atoms_build_one_term():
    launch = mp.Launch(PoolRef())
    for built in (mp.launch(), mp.Executor().launch(), mp.Executor(PoolRef()).launch()):
        assert nu.tree.equal(built, mp.launch())
        assert nu.tree.equal(nu.tree.children(built)[0], launch)
    w = nu.Literal({"kind": "mp", "level": "worker", "id": "mp:x:w7"})
    assert nu.tree.equal(mp.Executor("gpu").kill(w), mp.Kill(PoolRef("gpu"), w))
    assert nu.tree.equal(executor.ops.dispatch(PoolRef(), RESIDENT), mp.dispatch(RESIDENT))
    assert type(nu.tree.children(mp.dispatch(RESIDENT))[0]) is mp.Dispatch


def test_mp_speaks_the_protocol_names():
    assert mp.ExecutorClosed is ExecutorClosed
    assert mp.Cancelled is Cancelled
    assert mp.UnknownHandle is UnknownHandle
    assert mp.StatusRecord is executor.StatusRecord
    for gone in ("PoolClosed", "Interrupted", "UnknownWorker", "WorkerStatus"):
        assert not hasattr(mp, gone)
    assert mp.Executor.capabilities == WorkerPool.capabilities
    assert WorkerPool.kind == "mp"


def test_import_nustd_stays_lazy():
    code = "import sys, nustd; print(sorted(m for m in ('nustd.executor', 'nustd.mp', 'nustd.tasks', 'nustd.threads') if m in sys.modules))"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)  # noqa: S603
    assert done.stdout.strip() == "[]"


# --- handles -----------------------------------------------------------------------


def test_a_worker_handle_identifies_the_process(pool):
    w = pool.launch()
    assert json.loads(json.dumps(w)) == w
    assert (w["kind"], w["level"], w["pool"]) == ("mp", "worker", "nu-test-executor")
    assert w["id"] == f"mp:{pool.ids.owner}:w{w['wid']}"
    assert w["pgid"] == w["pid"]
    assert w["proc_start"] == _proc_start(w["pid"])
    status = pool.status(w)
    assert isinstance(status, StatusRecord)
    assert (status.handle["wid"], status.handle["pid"], status.handle.get("pgid")) == (
        w["wid"],
        w["pid"],
        w["pid"],
    )
    assert pool.workers() == [w]


def test_a_task_handle_carries_its_worker(pool):
    w = pool.launch()
    t = pool.dispatch(RESIDENT, w)
    assert t["id"] == f"{w['id']}.j{t['job']}"
    assert t["owns_worker"] is False
    assert worker_of(t) == w
    assert pool.status(w).jobs == (t["id"],)


def test_a_handle_from_another_pool_is_unknown_to_its_verbs():
    a, b = WorkerPool(name="nu-test-a"), WorkerPool(name="nu-test-b")
    a.setup(None)  # type: ignore[arg-type]
    b.setup(None)  # type: ignore[arg-type]
    try:
        w = a.launch()
        with pytest.raises(UnknownHandle):
            b.teleport(w, nu.Add(1, 1))
        assert b.status(w).state == "running"  # by probe
        b.kill(w)  # by reap
        assert a.wait(w, 5).state == "ended"
    finally:
        a.cleanup()
        b.cleanup()


# --- owned workers ------------------------------------------------------------------


def test_dispatch_with_no_worker_owns_one_and_its_end_stops_it(pool):
    t = pool.dispatch(ok_body())
    assert t["owns_worker"] is True
    assert pool.wait(t, 10).exit == "ok"
    w = worker_of(t)
    assert _until(lambda: pool.status(w).state == "ended")
    assert pool.status(w).cause == "stopped"
    assert pool.workers() == []


def test_cancel_on_a_task_that_owns_its_worker_reaches_sync_code(pool):
    t = pool.dispatch(Spin(60))
    time.sleep(0.3)
    pool.cancel(t)
    assert pool.wait(t, 10).exit == "cancelled"


def test_kill_of_one_task_ends_its_siblings_killed_and_names_it(pool):
    w = pool.launch()
    a, b = pool.dispatch(RESIDENT, w), pool.dispatch(RESIDENT, w)
    pool.kill(a)
    assert pool.wait(a, 5).exit == "killed"
    sibling = pool.wait(b, 5)
    assert sibling.exit == "killed"
    assert a["id"] in str(sibling.error)
    assert pool.status(w).cause == "killed"


def test_interrupt_on_a_worker_flags_every_task(pool):
    w = pool.launch()
    a, b = pool.dispatch(cooperative(), w), pool.dispatch(cooperative(), w)
    time.sleep(0.2)
    pool.interrupt(w)
    assert pool.wait(a, 5).exit == "interrupted"
    assert pool.wait(b, 5).exit == "interrupted"
    assert pool.status(w).state == "running"  # the worker serves on


def test_cancel_on_a_worker_is_sigint_and_it_serves_on(pool):
    w = pool.launch()
    t = pool.dispatch(Spin(60), w)
    time.sleep(0.3)
    pool.cancel(w)
    assert pool.wait(t, 5).exit == "cancelled"
    assert pool.teleport(w, nu.Add(1, 1)) == 2


def test_stop_on_a_worker_ends_its_tasks_stopped(pool):
    w = pool.launch()
    t = pool.dispatch(RESIDENT, w)
    assert pool.stop(w).cause == "stopped"
    assert pool.status(t).exit == "stopped"


def test_a_crash_leaves_its_tasks_lost_and_worker_gone_carries_the_cause(pool):
    w = pool.launch()
    t = pool.dispatch(RESIDENT, w)
    with pytest.raises(mp.WorkerGone) as gone:
        pool.teleport(w, Die(3))
    assert (gone.value.cause, gone.value.exitcode) == ("crashed", 3)
    assert gone.value.handle["id"] == w["id"]
    lost = pool.wait(t, 5)
    assert (lost.exit, lost.cause) == ("lost", "crashed")


def test_a_closed_pool_refuses_with_a_cause():
    p = WorkerPool(name="nu-test-closed")
    p.setup(None)  # type: ignore[arg-type]
    p.cleanup()
    with pytest.raises(ExecutorClosed) as closed:
        p.launch()
    assert closed.value.cause == "stopped"


# --- probe and reap ---------------------------------------------------------------


def _sleeper() -> subprocess.Popen:
    return subprocess.Popen(["/bin/sleep", "60"], start_new_session=True)


def test_probe_and_reap_check_the_start_time_before_signalling():
    proc = _sleeper()
    try:
        assert _until(lambda: _proc_start(proc.pid) is not None)
        real = {"kind": "mp", "level": "worker", "id": "mp:x:w0", "pid": proc.pid, "pgid": proc.pid}
        reused = {**real, "proc_start": "not its start time"}
        assert WorkerPool.probe(reused).state == "ended"
        WorkerPool.reap(reused)
        time.sleep(0.2)
        assert proc.poll() is None, "a pid with another start time is another process"

        same = {**real, "proc_start": _proc_start(proc.pid)}
        assert WorkerPool.probe(same).state == "running"
        WorkerPool.reap(same)
        assert proc.wait(5) == -signal.SIGKILL
        assert WorkerPool.probe(same).state == "ended"
    finally:
        if proc.poll() is None:
            proc.kill()


_FROM_OUTSIDE = textwrap.dedent(
    """
    import json, sys
    import nu
    from nustd import mp
    handle = json.loads(sys.argv[1])
    before = nu.run(mp.status(nu.Literal(handle)))[0]
    nu.run(mp.kill(nu.Literal(handle)))
    print(json.dumps(before.state))
    """
)


def _outside(handle: dict) -> str:
    done = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
        [sys.executable, "-c", _FROM_OUTSIDE, json.dumps(handle)],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_status_and_kill_a_worker_by_handle_from_another_process(pool):
    w = pool.launch()
    pool.dispatch(Spin(60), w)
    assert _outside(w) == "running"
    status = pool.wait(w, 5)
    assert status.state == "ended"
    assert status.cause == "crashed"  # nobody here asked


def test_a_stale_handle_reads_ended_and_is_not_signalled(pool):
    w = pool.launch()
    pool.kill(w)
    assert _outside(w) == "ended"
    assert not _alive(w["pid"]) or WorkerPool.probe(w).state == "ended"
