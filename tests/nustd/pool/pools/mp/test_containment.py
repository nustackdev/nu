"""Containment and identity: groups, the parent watch, signals in the carrier, names.

Real processes, checked by pid and pgid: ``os.kill(pid, 0)`` for a process,
``os.killpg(pgid, 0)`` for a whole group, ``/bin/ps`` for one that is dead
but not reaped yet. The host-side scenarios run a helper host process
(``_support.pool_host``) so the host itself can be SIGKILLed or signalled as
a group.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from _support import pool_host
from _support.pool_carriers import (
    RESIDENT,
    CrashInInit,
    Die,
    Guarded,
    LeftThread,
    LeftWork,
    Lingering,
    NestedSpawn,
    Shell,
    Sleeper,
    SlowTouch,
    Spin,
    Stubborn,
    TermAtHangup,
    Touch,
    carrier_handle,
)

import nu
from nustd.pool.pools.mp import (
    Cancelled,
    CarrierGone,
    CarrierStatus,
    ProcessPool,
    UnknownHandle,
    fabric,
)


pytestmark = pytest.mark.slow

# A carrier handles SIGTERM itself (``SystemExit``), so a clean exit on it is 143.
TERMED = 128 + signal.SIGTERM


# --- helpers ----------------------------------------------------------------


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def _group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def _dead(pid: int) -> bool:
    """Gone, or a zombie: killed and not reaped yet, which only a join can finish."""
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


@pytest.fixture
def pool():
    p = ProcessPool(name="nu-test-contain")
    p.setup(None)
    try:
        yield p
    finally:
        p.cleanup()


class _Host:
    """The helper host process, its JSON lines read on a thread so a wait can time out."""

    def __init__(self, mode: str, *, own_group: bool = False) -> None:
        lib = Path(pool_host.__file__).resolve().parents[1]
        env = {**os.environ, "PYTHONPATH": str(lib)}
        self.proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "_support.pool_host", mode],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            text=True,
            start_new_session=own_group,
        )
        self._lines: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def line(self, timeout: float = 30.0) -> dict:
        line = self._lines.get(timeout=timeout)
        assert line is not None, f"host ended early: {self.proc.stderr.read()}"  # type: ignore[union-attr]
        return json.loads(line)

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=10)


# --- the host goes away -------------------------------------------------------


def test_host_sigkilled_leaves_nothing():
    """Idle, sync-blocked and subprocess-holding carriers all end soon after the host's SIGKILL.

    The parent watch sends SIGTERM to each group, then SIGKILL a second later:
    about one second on an idle machine. The wait is wider so a loaded machine
    (a parallel suite) does not fail it; a carrier left alive still does.
    """
    host = _Host("kill")
    try:
        state = host.line()
        pids = [pid for _, pid, _ in state["carriers"]]
        pgids = [pgid for _, _, pgid in state["carriers"]]
        sleeper = state["sleeper"]
        assert all(_pid_alive(pid) for pid in pids)
        assert _pid_alive(sleeper)
        assert pgids == pids  # each carrier leads its own group
        assert os.getpgid(sleeper) in pgids  # the subprocess is in its carrier's group

        host.proc.kill()  # SIGKILL: no cleanup of any kind on the host side
        host.proc.wait(timeout=10)
        assert _wait(lambda: all(_dead(pid) for pid in [*pids, sleeper]), timeout=10)
        assert _wait(lambda: not any(_group_alive(pgid) for pgid in pgids), timeout=10)
    finally:
        host.close()


def test_a_carrier_stopping_as_its_host_dies_takes_its_group_with_it():
    """The host asks a stop and dies before the reap: no one is left to sweep the carrier's group.

    The subprocess ignores SIGTERM and the carrier exits before its parent
    watch gets to SIGKILL, so only the carrier's own sweep on the way out
    ends it.
    """
    host = _Host("stop_then_die")
    try:
        state = host.line()
        sleeper, carrier = state["sleeper"], state["carrier"]
        assert os.getpgid(sleeper) == state["pgid"] == carrier
        host.proc.wait(timeout=10)
        assert _wait(lambda: _dead(carrier), timeout=10)
        assert _wait(lambda: _dead(sleeper), timeout=5), "the subprocess outlived its carrier"
    finally:
        host.close()
        with contextlib.suppress(Exception):
            os.kill(state["sleeper"], signal.SIGKILL)


def test_a_host_dying_as_its_carrier_looks_it_up_still_gets_the_group_swept():
    """The parent goes between the carrier's check and its step into the parent's group.

    There is no group left to step into then, and no one left to sweep at
    the reap: the carrier takes its own group, itself with it.
    """
    host = _Host("die_at_sweep", own_group=True)
    try:
        state = host.line()
        sleeper, carrier = state["sleeper"], state["carrier"]
        assert os.getpgid(sleeper) == state["pgid"] == carrier
        assert host.proc.wait(timeout=10) == -signal.SIGKILL  # the carrier got as far as its sweep
        assert _wait(lambda: _dead(carrier), timeout=10)
        assert _wait(lambda: _dead(sleeper), timeout=0.5), "the subprocess outlived its carrier"
    finally:
        host.close()
        with contextlib.suppress(Exception):
            os.kill(state["sleeper"], signal.SIGKILL)


def test_the_parent_watch_never_signals_a_group_the_carrier_only_stepped_into(monkeypatch):
    """The watch reads the carrier's group once: a sweep stepping into the parent's group meanwhile is not it.

    The host dying as its carrier leaves wakes the watch while the sweep
    hops groups. Read twice, the check could see the carrier's own group
    and the signal go to the parent's: the shell job or outer carrier
    around it.
    """
    me, parents = os.getpid(), os.getpid() + 1
    groups = iter([me, parents])  # the hop lands between two reads
    sent: list[tuple[str, int]] = []
    monkeypatch.setattr(fabric._carrier.os, "getpgrp", lambda: next(groups, parents))
    monkeypatch.setattr(
        fabric._carrier.os, "killpg", lambda pgid, sig: sent.append(("killpg", pgid))
    )
    monkeypatch.setattr(fabric._carrier.os, "kill", lambda pid, sig: sent.append(("kill", pid)))
    fabric._carrier._end_group(signal.SIGTERM)
    assert sent == [("killpg", me)]


def test_sigint_to_the_hosts_group_reaches_only_the_host():
    """Carriers are outside the host's group: a group SIGINT interrupts the host alone."""
    host = _Host("sigint", own_group=True)
    try:
        state = host.line()
        assert state["ready"]
        pids = state["pids"]
        os.killpg(host.proc.pid, signal.SIGINT)  # the whole group, as a terminal would
        report = host.line()
        assert report["interrupted"] is True
        assert report["spin_running"] is True  # the sync body never saw the SIGINT
        assert report["idle_answers"] == 3
        done = host.line()
        assert done["cleaned"] is True and done["carriers"] == []
        assert host.proc.wait(timeout=10) == 0
        assert all(not _pid_alive(pid) for pid in pids)
    finally:
        host.close()


def test_host_exit_without_cleanup_neither_hangs_nor_leaks():
    """Not daemon processes, so only the pool's atexit hook keeps the interpreter from joining them."""
    host = _Host("exit")
    try:
        state = host.line()
        pids = state["pids"]
        start = time.monotonic()
        assert host.proc.wait(timeout=10) == 0
        assert time.monotonic() - start < 3.0
        assert _wait(lambda: all(_dead(pid) for pid in pids), timeout=2.0)
    finally:
        host.close()


# --- SIGINT in the carrier ------------------------------------------------------


def test_sigint_interrupts_a_sync_busy_body_and_the_carrier_serves_on(pool):
    w = pool.launch()
    pgid = pool.status(w).handle.get("pgid")
    outcome: list[object] = []

    def call() -> None:
        try:
            outcome.append(pool.teleport(Spin(30), w))
        except BaseException as exc:
            outcome.append(exc)

    t = threading.Thread(target=call, daemon=True)
    t.start()
    time.sleep(0.3)  # the body is spinning and holds the carrier's loop
    start = time.monotonic()
    os.killpg(pgid, signal.SIGINT)
    t.join(timeout=5)
    assert not t.is_alive()
    assert time.monotonic() - start < 1.0
    assert isinstance(outcome[0], Cancelled)
    assert outcome[0].handle["num"] == w["num"]
    # The carrier is still there and serves the next request.
    assert pool.status(w).state != "ended"
    assert pool.teleport(nu.Add(1, 2), w) == 3


def test_sigint_ends_a_dispatched_sync_body(pool):
    w = pool.launch()
    pool.dispatch(Spin(30), w)
    assert pool.status(w).run is not None
    time.sleep(0.2)
    os.killpg(pool.status(w).handle.get("pgid"), signal.SIGINT)
    assert _wait(lambda: pool.status(w).run is None, timeout=2.0)
    assert pool.teleport(nu.Add(2, 2), w) == 4


def test_sigint_cancels_an_idle_carriers_async_body_cooperatively(pool):
    """No sync body on the main thread: the runs are cancelled instead, and the carrier stays."""
    w = pool.launch()
    pool.dispatch(RESIDENT, w)
    assert pool.status(w).run is not None
    os.killpg(pool.status(w).handle.get("pgid"), signal.SIGINT)
    assert _wait(lambda: pool.status(w).run is None, timeout=2.0)
    assert pool.status(w).state != "ended"
    assert pool.teleport(nu.Add(3, 4), w) == 7


def test_sigint_on_a_quiet_carrier_is_harmless(pool):
    w = pool.launch()
    os.killpg(pool.status(w).handle.get("pgid"), signal.SIGINT)
    time.sleep(0.1)
    assert pool.status(w).state != "ended"
    assert pool.teleport(nu.Add(5, 5), w) == 10


def test_sigint_on_a_busy_body_ends_that_run_and_the_queue_goes_on(pool):
    """One interrupt, one run: the busy body ends, the run queued behind it starts after."""
    w = pool.launch()
    outcome: list[object] = []

    def call() -> None:
        try:
            outcome.append(pool.teleport(Spin(30), w))
        except BaseException as exc:
            outcome.append(exc)

    t = threading.Thread(target=call, daemon=True)
    t.start()
    assert _wait(lambda: pool.status(w).run is not None, timeout=2.0)
    queued = pool.dispatch(nu.Add(1, 1), w)
    assert pool.status(queued).state == "pending"
    time.sleep(0.3)
    os.killpg(pool.status(w).handle.get("pgid"), signal.SIGINT)
    t.join(timeout=5)
    assert isinstance(outcome[0], Cancelled)
    assert pool.wait(queued, 5).exit == "ok"
    assert pool.teleport(nu.Add(1, 1), w) == 2


# --- SIGTERM in the carrier ---------------------------------------------------


def test_sigterm_runs_ctx_teardown_and_the_bodys_finally(tmp_path):
    torn = tmp_path / "torn"
    fin = tmp_path / "finally"
    pool = ProcessPool(name="nu-test-term", ctx=nu.Provide(Touch, kwargs={"path": str(torn)}))
    pool.setup(None)
    try:
        w = pool.launch()
        pool.dispatch(Guarded(str(fin), 30), w)  # sync sleep: holds the loop
        time.sleep(0.2)
        os.kill(pool.status(w).handle["pid"], signal.SIGTERM)
        assert pool.wait(w, timeout=5.0).exitcode == TERMED
        assert fin.read_text() == "finally ran"
        assert torn.read_text() == "torn down"
        # A SIGTERM the pool did not send is a loss, not a stop.
        assert (pool.status(w).exitcode, pool.status(w).cause) == (TERMED, "crashed")
    finally:
        pool.cleanup()


def test_kill_skips_the_teardown(tmp_path):
    """Kill is SIGKILL to the group: nothing in the carrier runs, ``Stop`` is the polite one."""
    torn = tmp_path / "torn"
    pool = ProcessPool(name="nu-test-killterm", ctx=nu.Provide(Touch, kwargs={"path": str(torn)}))
    pool.setup(None)
    try:
        w = pool.launch()
        pool.kill(w)
        assert not torn.exists()
        assert (pool.status(w).exitcode, pool.status(w).cause) == (-signal.SIGKILL, "killed")
    finally:
        pool.cleanup()


def test_cause_tells_the_pools_own_kill_from_an_outside_signal():
    """``killed`` only when the pool sent the signal; any other signal reads ``crashed``."""
    pool = ProcessPool(name="nu-test-cause")
    pool.setup(None)
    try:
        own, sigkilled, sigtermed = pool.launch(), pool.launch(), pool.launch()
        pool.kill(own)
        os.kill(pool.status(sigkilled).handle["pid"], signal.SIGKILL)
        os.kill(pool.status(sigtermed).handle["pid"], signal.SIGTERM)
        for w in (sigkilled, sigtermed):
            assert pool.wait(w, timeout=5.0).state == "ended"
        assert (pool.status(own).exitcode, pool.status(own).cause) == (-signal.SIGKILL, "killed")
        assert (pool.status(sigkilled).exitcode, pool.status(sigkilled).cause) == (
            -signal.SIGKILL,
            "crashed",
        )
        assert pool.status(sigtermed).exitcode in (TERMED, -signal.SIGTERM)
        assert pool.status(sigtermed).cause == "crashed"
        for w, cause in ((own, "killed"), (sigkilled, "crashed")):
            with pytest.raises(CarrierGone) as gone:
                pool.teleport(nu.Add(1, 1), w)
            assert gone.value.cause == cause
    finally:
        pool.cleanup()


def test_sigterm_outside_a_body_winds_the_carrier_down_in_order(tmp_path):
    """No body on the main thread (idle in select, or a resident async body): still a clean 143."""
    marks = [tmp_path / "running", tmp_path / "resident"]
    pool = ProcessPool(name="nu-test-termidle")
    pool.setup(None)
    try:
        idle = pool.launch(nu.Provide(Touch, kwargs={"path": str(marks[0])}))
        resident = pool.launch(nu.Provide(Touch, kwargs={"path": str(marks[1])}))
        pool.dispatch(RESIDENT, resident)
        for w in (idle, resident):
            os.kill(pool.status(w).handle["pid"], signal.SIGTERM)
            assert pool.wait(w, timeout=5.0).exitcode == TERMED
        for mark in marks:
            assert mark.read_text() == "torn down"
    finally:
        pool.cleanup()


def test_a_second_sigterm_does_not_cut_the_teardown(tmp_path):
    """The carrier's SIGTERM is one-shot: repeats land during the teardown and are ignored."""
    mark = tmp_path / "torn"
    pool = ProcessPool(
        name="nu-test-twoterm",
        ctx=nu.Provide(SlowTouch, kwargs={"path": str(mark), "seconds": 0.4}),
    )
    pool.setup(None)
    try:
        w = pool.launch()
        pid = pool.status(w).handle["pid"]
        for _ in range(3):
            os.kill(pid, signal.SIGTERM)
            time.sleep(0.1)
        assert pool.wait(w, timeout=5.0).exitcode == TERMED
        assert mark.read_text() == "torn down"
    finally:
        pool.cleanup()


def test_cleanup_lets_every_carrier_finish_ctx_teardown(tmp_path):
    """The close's stop frame lets every teardown run in full, in parallel; each exits 0."""
    for round_ in range(3):
        pool = ProcessPool(name="nu-test-close-teardown")
        pool.setup(None)
        marks = []
        for i, seconds in enumerate((0.6, 0.2, 0.2)):
            mark = tmp_path / f"r{round_}-w{i}"
            marks.append(mark)
            pool.launch(nu.Provide(SlowTouch, kwargs={"path": str(mark), "seconds": seconds}))
        ids = pool.carriers()
        start = time.monotonic()
        pool.cleanup()
        assert 0.6 <= time.monotonic() - start < 1.5  # the slowest teardown, not their sum
        for mark in marks:
            assert mark.read_text() == "torn down"
        assert [pool.status(w).exitcode for w in ids] == [0] * 3
        assert {pool.status(w).cause for w in ids} == {"stopped"}


async def test_every_exit_code_is_recorded_across_many_cleanups():
    """Nothing polls a process another thread is reaping, so no code is lost to ECHILD."""
    codes: list[int | None] = []
    for _ in range(30):
        pool = ProcessPool(name="nu-test-codes")
        pool.setup(None)
        ids = await asyncio.gather(pool.alaunch(), pool.alaunch())
        pool.cleanup()
        codes.extend(pool.status(w).exitcode for w in ids)
    assert codes == [0] * 60


# --- the group ---------------------------------------------------------------


def test_kill_takes_a_bodys_subprocess_with_it(pool):
    w = pool.launch()
    sleeper = pool.teleport(Sleeper(600), w)
    assert _pid_alive(sleeper)
    assert os.getpgid(sleeper) == pool.status(w).handle.get("pgid")
    pool.kill(w)
    assert _wait(lambda: _dead(sleeper), timeout=2.0)


def test_a_stopped_carrier_takes_its_bodys_subprocess_with_it_on_its_own(pool, monkeypatch):
    """The carrier sweeps its group as it leaves, before any reap: a parent killed meanwhile cannot leave it behind.

    The parent's own sweep at the reap is turned off here; the carrier still
    exits 0, so its sweep spared it.
    """
    monkeypatch.setattr(fabric._Carrier, "_sweep", lambda self: None)
    w = pool.launch()
    sleeper = pool.teleport(Sleeper(600), w)
    pool.stop(w)
    assert _wait(lambda: _dead(sleeper), timeout=5.0)
    status = pool.status(w)
    assert (status.exitcode, status.cause) == (0, "stopped")


@pytest.mark.parametrize("via", ["process", "thread"])
def test_a_stop_lets_what_the_carriers_exit_waits_on_finish_within_grace(pool, tmp_path, via):
    """The carrier's own sweep comes after the interpreter's exit joined what a body left.

    A non-daemon child, or a thread waiting on a subprocess, still at work
    when the stop lands finishes within the grace, as with the sweep at the
    reap alone: a stop gives it the polite window, only past it does the
    ladder kill.
    """
    mark = tmp_path / "mark"
    w = pool.launch()
    pool.teleport(LeftWork(str(mark), 1.0, via=via), w)
    status = pool.stop(w, grace=10.0)
    assert (status.exitcode, status.cause) == (0, "stopped")
    assert mark.exists(), "the stop killed work it had the grace to let finish"


def test_a_carrier_held_up_on_its_way_out_can_still_be_killed(pool):
    """It keeps a group of its own while held up, and its sweep steps back into one: the kill still reaches it.

    A thread a body left running holds the exit up after SIGTERM: the kill
    must end it at once, not wait for the thread.
    """
    w = pool.launch()
    carrier = pool.status(w).handle["pid"]
    pool.teleport(Lingering(30), w)
    os.kill(carrier, signal.SIGTERM)
    time.sleep(0.5)  # its teardown ran; the thread holds the exit, its sweep still to come
    assert _pid_alive(carrier)
    assert os.getpgid(carrier) == carrier
    t = time.monotonic()
    pool.kill(w)
    assert _wait(lambda: _dead(carrier), timeout=3.0)
    assert time.monotonic() - t < 3.0


def test_a_sigterm_landing_as_the_carrier_leaves_does_not_cut_its_sweep(pool, monkeypatch):
    """A stop signal that arrives once the carrier is on its way out finds it leaving anyway.

    Raised there it would skip the sweep, and with the parent's sweep off
    (a parent killed meanwhile) the subprocess would be left running.
    """
    monkeypatch.setattr(fabric._Carrier, "_sweep", lambda self: None)
    w = pool.launch()
    sleeper = pool.teleport(Sleeper(600), w)
    pool.teleport(TermAtHangup(), w)
    pool.stop(w)
    assert _wait(lambda: _dead(sleeper), timeout=5.0)
    status = pool.status(w)
    assert (status.exitcode, status.cause) == (0, "stopped")


def test_kill_reaches_a_carrier_held_up_on_its_way_out_and_its_group(pool):
    """A carrier whose exit a left thread holds up is still the pool's to kill, its group with it.

    The thread keeps its interpreter from exiting once the loop is gone, so
    the carrier's own sweep, the last thing its exit does, has not run: the
    kill takes the carrier and what its bodies started.
    """
    w = pool.launch()
    pool.teleport(LeftThread(600), w)
    sleeper = pool.teleport(Sleeper(600), w)
    pid = pool.status(w).handle["pid"]
    os.kill(pid, signal.SIGTERM)
    time.sleep(0.5)  # its teardown ran; the thread holds the exit
    assert _pid_alive(pid)
    pool.kill(w)
    status = pool.status(w)
    assert (status.state, status.exitcode, status.cause) == ("ended", -signal.SIGKILL, "killed")
    assert _wait(lambda: _dead(sleeper), timeout=2.0)


def test_the_ladders_last_rung_reaches_a_carrier_held_up_on_its_way_out(pool):
    """A carrier that left on SIGTERM and then hangs in its exit still ends by SIGKILL within ``grace``."""
    w = pool.launch()
    pool.teleport(LeftThread(600), w)
    # Only SIGTERM ends this body, and an exit on SIGTERM has no deadline of its own.
    pool.dispatch(Stubborn(600), w)
    time.sleep(0.2)
    start = time.monotonic()
    status = pool.stop(w, grace=2.0)
    assert time.monotonic() - start < 2.5
    assert (status.state, status.exitcode, status.cause) == ("ended", -signal.SIGKILL, "killed")
    assert _dead(status.handle["pid"])


def test_cleanup_takes_every_groups_subprocesses_with_it():
    pool = ProcessPool(name="nu-test-groups")
    pool.setup(None)
    ids = [pool.launch() for _ in range(2)]
    sleepers = [pool.teleport(Sleeper(600), w) for w in ids]
    pgids = [pool.status(w).handle.get("pgid") for w in ids]
    pool.cleanup()
    assert _wait(lambda: all(_dead(pid) for pid in sleepers), timeout=2.0)
    assert _wait(lambda: not any(_group_alive(pgid) for pgid in pgids), timeout=2.0)


def test_signals_go_to_the_pid_alone_until_the_group_is_known(pool, monkeypatch):
    """Before ``ready`` there is no group to trust, and the host's own group is never it."""
    w = pool.launch()
    handle = pool._carriers[w["num"]]
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(fabric.os, "kill", lambda pid, sig: calls.append(("kill", pid)))
    monkeypatch.setattr(fabric.os, "killpg", lambda pgid, sig: calls.append(("killpg", pgid)))

    handle._signal(0)
    assert calls == [("killpg", handle.pid)]  # ready came: the group

    handle.pgid = None  # as before ready
    handle._signal(0)
    assert calls[-1] == ("kill", handle.pid)

    handle.pgid = os.getpgrp()  # the child failed to leave our group
    handle._signal(0)
    assert calls[-1] == ("kill", handle.pid)
    handle.pgid = handle.pid


def test_a_crash_during_ctx_entry_still_sweeps_the_group(tmp_path):
    """The group is reported before the ctx is entered, so a subprocess the ctx started dies with the carrier."""
    pidfile = tmp_path / "sleeper"
    pool = ProcessPool(name="nu-test-initcrash")
    pool.setup(None)
    try:
        with pytest.raises(CarrierGone):
            pool.launch(nu.Provide(CrashInInit, kwargs={"path": str(pidfile), "code": 3}))
        sleeper = int(pidfile.read_text())
        assert _wait(lambda: _dead(sleeper), timeout=2.0)
        assert pool.carriers() == []
        first = carrier_handle(pool, 0)
        assert (pool.status(first).exitcode, pool.status(first).cause) == (3, "init_failed")
    finally:
        pool.cleanup()


def test_a_shell_child_does_not_hold_the_carriers_pipe_open(pool, tmp_path):
    """Inherited descriptors are closed on exec: a crash is seen even with a shell child alive."""
    pidfile = tmp_path / "sleeper"
    w = pool.launch()
    pool.teleport(Shell(f"/bin/sleep 600 & echo $! > {pidfile}"), w)
    sleeper = int(pidfile.read_text())
    assert _pid_alive(sleeper)
    with pytest.raises(CarrierGone) as gone:
        pool.teleport(Die(3), w)
    assert (gone.value.cause, gone.value.exitcode) == ("crashed", 3)
    assert pool.wait(w, timeout=4.0).exitcode == 3
    assert _wait(lambda: _dead(sleeper), timeout=2.0)


def test_a_body_can_use_multiprocessing(pool):
    """Carriers are not daemon processes, so a body may spawn children of its own."""
    w = pool.launch()
    assert pool._carriers[w["num"]].proc.daemon is False
    pid, pgid = pool.teleport(NestedSpawn(), w)
    assert pid != pool.status(w).handle["pid"]
    assert pgid == pool.status(w).handle.get(
        "pgid"
    )  # in the carrier's group, where every killpg reaches it
    assert _wait(lambda: _dead(pid), timeout=2.0)


# --- identity ------------------------------------------------------------------


def test_pid_pgid_and_name_are_readable_alive_and_after_exit(pool):
    before = time.time()
    w = pool.launch()
    status = pool.status(w)
    assert isinstance(status, CarrierStatus)
    assert status.handle["num"] == w["num"]
    assert status.handle["pid"] == pool._carriers[w["num"]].proc.pid
    assert status.handle.get("pgid") == status.handle["pid"] == os.getpgid(status.handle["pid"])
    assert status.handle.get("pgid") != os.getpgrp()
    assert status.handle["title"] == f"nu:{pool.name}-{w['num']}"
    assert before <= status.started_at <= time.time()
    assert (status.state, status.exitcode, status.cause) == ("running", None, None)

    pool.kill(w)
    assert w not in pool.carriers()
    after = pool.status(w)
    assert (
        after.handle["pid"] == status.handle["pid"]
        and after.handle.get("pgid") == status.handle.get("pgid")
        and after.handle["title"] == status.handle["title"]
    )
    assert after.started_at == status.started_at
    assert (after.state, after.exitcode, after.cause) == ("ended", -signal.SIGKILL, "killed")
    with pytest.raises(UnknownHandle):
        pool.status(carrier_handle(pool, 999))


def test_name_is_visible_in_ps(pool):
    w = pool.launch()
    pid, name = pool.status(w).handle["pid"], pool.status(w).handle["title"]
    if sys.platform.startswith("linux"):
        assert Path(f"/proc/{pid}/comm").read_text().strip() == name[:15]
    try:
        import setproctitle  # noqa: F401
    except ImportError:
        if not sys.platform.startswith("linux"):
            pytest.skip("setproctitle not installed: no way to title a process on mac")
        return
    command = subprocess.run(  # noqa: S603
        ["/bin/ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, check=False
    ).stdout.strip()
    assert command.startswith(name)


def test_non_spawn_start_methods_are_refused():
    with pytest.raises(ValueError, match="spawn"):
        ProcessPool(start_method="fork")
    with pytest.raises(ValueError, match="spawn"):
        ProcessPool(start_method="forkserver")
