"""Status and kill by handle with nothing bound: the module's ref names the fabric that answers.

The protocol knows no pool. ``mp.status(handle)`` with no pool bound is
answered by ``ProcessPool.probe``, ``mp.kill(handle)`` by ``ProcessPool.reap``.
A handle of another kind is refused, and so is the bare ``PoolRef()``.
"""

from __future__ import annotations

import signal
import subprocess
import time

import pytest

import nu
import nustd.pool as protocol
from nustd.pool import UnknownHandle, Unsupported
from nustd.pool.pools import mp
from nustd.pool.pools.mp.resources import _proc_start


CLUSTER = {"kind": "cluster", "carrier": "cluster:x:c0"}


@pytest.fixture
def sleeper():
    proc = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True)
    try:
        deadline = time.monotonic() + 10
        while _proc_start(proc.pid) is None and time.monotonic() < deadline:
            time.sleep(0.01)
        handle = {
            "kind": "mp",
            "carrier": "mp:x:c0",
            "pid": proc.pid,
            "pgid": proc.pid,
            "proc_start": _proc_start(proc.pid),
        }
        yield proc, handle
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


# --- status ---------------------------------------------------------------------


def test_status_with_nothing_bound_falls_back_to_the_fabric_probe(sleeper):
    _, handle = sleeper
    assert nu.run(mp.status(nu.Literal(handle)))[0].state == "running"


async def test_status_with_nothing_bound_falls_back_on_the_async_path(sleeper):
    _, handle = sleeper
    assert (await nu.arun(mp.status(nu.Literal(handle))))[0].state == "running"


def test_status_refuses_a_handle_of_another_kind():
    with pytest.raises(UnknownHandle, match=r"'cluster'.*'mp'"):
        nu.run(mp.status(nu.Literal(CLUSTER)))


# --- kill -----------------------------------------------------------------------


def test_kill_with_nothing_bound_falls_back_to_the_fabric_reap(sleeper):
    proc, handle = sleeper
    nu.run(mp.kill(nu.Literal(handle)))
    assert proc.wait(5) == -signal.SIGKILL


async def test_kill_with_nothing_bound_falls_back_on_the_async_path(sleeper):
    proc, handle = sleeper
    await nu.arun(mp.kill(nu.Literal(handle)))
    assert proc.wait(5) == -signal.SIGKILL


def test_kill_refuses_a_handle_of_another_kind():
    with pytest.raises(UnknownHandle, match=r"'cluster'.*'mp'"):
        nu.run(mp.kill(nu.Literal(CLUSTER)))


class _KillOnly(protocol.PoolFabric):
    kind = "killonly"
    capabilities = frozenset({"kill"})


class _KillOnlyRef(protocol.PoolRef):
    fabric = _KillOnly


def test_kill_by_handle_needs_cap_reap():
    handle = {"kind": "killonly", "carrier": "killonly:x:c0"}
    with pytest.raises(Unsupported, match="'reap'"):
        nu.run(protocol.Kill(_KillOnlyRef(), nu.Literal(handle)))


def test_a_run_handle_reads_and_kills_its_carrier(sleeper):
    proc, handle = sleeper
    run = {**handle, "run": "mp:x:r0"}
    status = nu.run(mp.status(nu.Literal(run)))[0]
    assert type(status).__name__ == "RunStatus" and status.state == "running"
    nu.run(mp.kill(nu.Literal(run)))
    assert proc.wait(5) == -signal.SIGKILL


# --- no pool named ----------------------------------------------------------------


def test_other_verbs_with_nothing_bound_still_need_the_pool(sleeper):
    _, handle = sleeper
    with pytest.raises(RuntimeError, match="no pool is bound"):
        nu.run(mp.interrupt(nu.Literal({**handle, "run": "mp:x:r0"})))


def test_a_bare_pool_ref_names_no_pool():
    with pytest.raises(TypeError, match=r"nustd\.pool\.pools\.cluster\.status"):
        protocol.PoolRef()
    with pytest.raises(TypeError, match="names no pool"):
        protocol.ops.status(None, nu.Literal(CLUSTER))
