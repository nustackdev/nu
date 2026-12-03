"""Status and kill by handle with nothing bound: the module's ref names the fabric that answers.

The protocol knows no executor. ``mp.status(handle)`` with no pool bound is
answered by ``WorkerPool.probe``, ``mp.kill(handle)`` by ``WorkerPool.reap``.
A handle of another kind is refused, and so is the bare ``ExecutorRef()``.
"""

from __future__ import annotations

import signal
import subprocess
import time

import pytest

import nu
from nustd import executor, mp
from nustd.executor import UnknownHandle, Unsupported
from nustd.mp.resources import _proc_start


CLUSTER = {"kind": "cluster", "level": "worker", "id": "cluster:x:w0"}


@pytest.fixture
def sleeper():
    proc = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True)
    try:
        deadline = time.monotonic() + 10
        while _proc_start(proc.pid) is None and time.monotonic() < deadline:
            time.sleep(0.01)
        handle = {
            "kind": "mp",
            "level": "worker",
            "id": "mp:x:w0",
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


class _KillOnly(executor.ExecutorFabric):
    kind = "killonly"
    capabilities = frozenset({"kill"})


class _KillOnlyRef(executor.ExecutorRef):
    fabric = _KillOnly


def test_kill_by_handle_needs_cap_reap():
    handle = {"kind": "killonly", "level": "worker", "id": "killonly:x:w0"}
    with pytest.raises(Unsupported, match="'reap'"):
        nu.run(executor.Kill(_KillOnlyRef(), nu.Literal(handle)))


# --- no executor named ----------------------------------------------------------------


def test_other_verbs_with_nothing_bound_still_need_the_executor(sleeper):
    _, handle = sleeper
    with pytest.raises(RuntimeError, match="no executor is bound"):
        nu.run(mp.interrupt(nu.Literal(handle)))


def test_a_bare_executor_ref_names_no_executor():
    with pytest.raises(TypeError, match=r"nustd\.cluster\.status"):
        executor.ExecutorRef()
    with pytest.raises(TypeError, match="names no executor"):
        executor.ops.status(None, nu.Literal(CLUSTER))
