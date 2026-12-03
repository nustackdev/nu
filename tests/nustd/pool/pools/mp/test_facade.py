"""mp on the pool protocol: handles, carriers of their own, probe and reap, the protocol names."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import textwrap
import time

import pytest
from _support.pool_bodies import Spin, cooperative, ok_body
from _support.pool_carriers import RESIDENT, AGuarded, Die

import nu
import nustd.pool as protocol
from nustd.pool import Cancelled, CarrierHandle, PoolClosed, UnknownHandle, carrier_of
from nustd.pool.pools import mp
from nustd.pool.pools.mp import CarrierStatus, ProcessPool, ProcessPoolRef, RunStatus
from nustd.pool.pools.mp.fabric import _proc_start


pytestmark = [pytest.mark.slow, pytest.mark.timeout(120)]


@pytest.fixture
def pool():
    p = ProcessPool(name="nu-test-pool", grace=2.0)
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
    launch = protocol.Launch(ProcessPoolRef())
    for built in (mp.launch(), mp.Pool().launch(), mp.Pool(ProcessPoolRef()).launch()):
        assert nu.tree.equal(built, mp.launch())
        assert nu.tree.equal(nu.tree.children(built)[0], launch)
    w = nu.Literal({"kind": "mp", "carrier": "mp:x:c7"})
    assert nu.tree.equal(mp.Pool("gpu").kill(w), protocol.Kill(ProcessPoolRef("gpu"), w))
    assert nu.tree.equal(protocol.ops.dispatch(ProcessPoolRef(), RESIDENT), mp.dispatch(RESIDENT))
    assert type(nu.tree.children(mp.dispatch(RESIDENT))[0]) is protocol.Dispatch
    assert not hasattr(mp, "Dispatch")


def test_mp_speaks_the_protocol_names():
    assert mp.PoolClosed is PoolClosed
    assert mp.Cancelled is Cancelled
    assert mp.UnknownHandle is UnknownHandle
    assert mp.RunStatus is protocol.RunStatus
    assert mp.CarrierStatus is protocol.CarrierStatus
    for gone in (
        "Interrupted",
        "UnknownWorker",
        "WorkerStatus",
        "StatusRecord",
        "Executor",
        "WorkerPool",
        "WorkerGone",
        "Workers",
        "workers",
    ):
        assert not hasattr(mp, gone)
    assert mp.Pool.capabilities == ProcessPool.capabilities
    assert ProcessPool.kind == "mp"


def test_import_nustd_stays_lazy():
    code = "import sys, nustd; print(sorted(m for m in ('nustd.pool', 'nustd.pool.pools.mp', 'nustd.pool.pools.tasks', 'nustd.pool.pools.threads') if m in sys.modules))"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)  # noqa: S603
    assert done.stdout.strip() == "[]"


# --- handles -----------------------------------------------------------------------


def test_a_carrier_handle_identifies_the_process(pool):
    w = pool.launch()
    assert json.loads(json.dumps(w)) == w
    assert (w["kind"], w["pool"]) == ("mp", "nu-test-pool")
    assert w["carrier"] == f"mp:{pool.ids.owner}:c{w['num']}"
    assert "run" not in w and "level" not in w
    assert w["pgid"] == w["pid"]
    assert w["proc_start"] == _proc_start(w["pid"])
    status = pool.status(w)
    assert isinstance(status, CarrierStatus)
    assert (status.handle["num"], status.handle["pid"], status.handle.get("pgid")) == (
        w["num"],
        w["pid"],
        w["pid"],
    )
    assert pool.carriers() == [w]


def test_a_run_handle_carries_its_carrier(pool):
    w = pool.launch()
    t = pool.dispatch(RESIDENT, w)
    assert set(t) - set(w) == {"run"}
    assert not pool._ticket_of(t).owns
    assert carrier_of(t) == w
    assert pool.status(w).run == t
    assert isinstance(pool.status(t), RunStatus)


def test_a_handle_from_another_pool_is_unknown_to_its_verbs():
    a, b = ProcessPool(name="nu-test-a"), ProcessPool(name="nu-test-b")
    a.setup(None)  # type: ignore[arg-type]
    b.setup(None)  # type: ignore[arg-type]
    try:
        w = a.launch()
        with pytest.raises(UnknownHandle):
            b.teleport(nu.Add(1, 1), w)
        assert b.status(w).state == "running"  # by probe
        b.kill(w)  # by reap
        assert a.wait(w, 5).state == "ended"
    finally:
        a.cleanup()
        b.cleanup()


# --- carriers of their own ------------------------------------------------------------------


def test_dispatch_with_no_carrier_owns_one_and_its_end_stops_it(pool):
    t = pool.dispatch(ok_body())
    assert pool._ticket_of(t).owns
    assert pool.wait(t, 10).exit == "ok"
    w = carrier_of(t)
    assert _until(lambda: pool.status(w).state == "ended")
    assert pool.status(w).cause == "stopped"
    assert pool.carriers() == []


def test_cancel_never_reaches_a_body_stuck_in_sync_code(pool):
    """Not even on a carrier the pool placed for it: the cancel waits for the body's next await."""
    t = pool.dispatch(Spin(2))
    time.sleep(0.3)
    pool.cancel(t)
    assert pool.wait(t, 0.5).state == "running"
    assert pool.wait(t, 10).exit == "cancelled"


def test_kill_of_a_run_kills_its_carrier_and_revokes_the_runs_queued_on_it(pool):
    w = pool.launch()
    a, b = pool.dispatch(RESIDENT, w), pool.dispatch(RESIDENT, w)
    assert pool.status(b).state == "pending"
    pool.kill(a)
    assert pool.wait(a, 5).exit == "killed"
    queued = pool.wait(b, 5)
    assert queued.exit == "revoked"
    assert queued.started_at is None
    assert pool.status(w).cause == "killed"


def test_run_verbs_refuse_a_carrier_handle(pool):
    w = pool.launch()
    for verb in (pool.revoke, pool.interrupt, pool.cancel):
        with pytest.raises(protocol.Unsupported):
            verb(w)
    with pytest.raises(protocol.Unsupported):
        pool.dispatch(ok_body(), pool.dispatch(ok_body(), w))


def test_a_carrier_the_pool_placed_takes_no_other_runs(pool):
    t = pool.dispatch(cooperative())
    with pytest.raises(protocol.PoolError):
        pool.dispatch(ok_body(), carrier_of(t))
    assert pool.carriers() == []  # placed carriers are the pool's, never listed
    pool.interrupt(t)
    assert pool.wait(t, 5).exit == "interrupted"


def test_cancel_of_a_run_on_a_held_carrier_spares_the_carrier(pool, tmp_path):
    w = pool.launch()
    fin = tmp_path / "finally"
    t = pool.dispatch(AGuarded(str(fin), 60), w)
    time.sleep(0.3)
    pool.cancel(t)
    assert pool.wait(t, 5).exit == "cancelled"
    assert fin.read_text() == "finally ran"
    assert pool.teleport(nu.Add(1, 1), w) == 2
    assert pool.status(w).state == "running"


def test_stop_on_a_carrier_ends_its_runs_stopped(pool):
    w = pool.launch()
    t = pool.dispatch(RESIDENT, w)
    assert pool.stop(w).cause == "stopped"
    assert pool.status(t).exit == "stopped"


def test_a_crash_ends_its_run_lost_and_carrier_gone_carries_the_cause(pool):
    w = pool.launch()
    with pytest.raises(mp.CarrierGone) as gone:
        pool.teleport(Die(3), w)
    assert (gone.value.cause, gone.value.exitcode) == ("crashed", 3)
    assert gone.value.handle["carrier"] == w["carrier"]
    assert pool.status(w).cause == "crashed"


def test_a_crash_ends_the_run_lost_and_revokes_its_queue(pool):
    w = pool.launch()
    t, queued = pool.dispatch(RESIDENT, w), pool.dispatch(ok_body(), w)
    os.kill(w["pid"], signal.SIGKILL)  # nobody here asked
    assert pool.wait(t, 5).exit == "lost"
    assert pool.wait(queued, 5).exit == "revoked"
    assert pool.status(w).cause == "crashed"


def test_a_closed_pool_refuses_with_a_cause():
    p = ProcessPool(name="nu-test-closed")
    p.setup(None)  # type: ignore[arg-type]
    p.cleanup()
    with pytest.raises(PoolClosed) as closed:
        p.launch()
    assert closed.value.cause == "stopped"


# --- probe and reap ---------------------------------------------------------------


def _sleeper() -> subprocess.Popen:
    return subprocess.Popen(["/bin/sleep", "60"], start_new_session=True)


def test_probe_and_reap_check_the_start_time_before_signalling():
    proc = _sleeper()
    try:
        assert _until(lambda: _proc_start(proc.pid) is not None)
        real = CarrierHandle(kind="mp", carrier="mp:x:c0", pid=proc.pid, pgid=proc.pid)
        reused = CarrierHandle(real, proc_start="not its start time")
        assert ProcessPool.probe(reused).state == "ended"
        ProcessPool.reap(reused)
        time.sleep(0.2)
        assert proc.poll() is None, "a pid with another start time is another process"

        same = CarrierHandle(real, proc_start=_proc_start(proc.pid))
        assert ProcessPool.probe(same).state == "running"
        ProcessPool.reap(same)
        assert proc.wait(5) == -signal.SIGKILL
        assert ProcessPool.probe(same).state == "ended"
    finally:
        if proc.poll() is None:
            proc.kill()


_FROM_OUTSIDE = textwrap.dedent(
    """
    import json, sys
    import nu
    from nustd.pool.pools import mp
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


def test_status_and_kill_a_carrier_by_handle_from_another_process(pool):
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
    assert not _alive(w["pid"]) or ProcessPool.probe(w).state == "ended"
