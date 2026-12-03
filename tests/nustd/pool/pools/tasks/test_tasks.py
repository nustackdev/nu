"""``nustd.pool.pools.tasks``: the asyncio task pool, past what the conformance suite covers.

The brief's edge cases: ``limit`` and pending, error isolation between
siblings, a body that swallows its cancel, ``strict``, the provide-site
Context, a body that blocks the loop, the gates, probe by handle, and the
group nested in an mp worker (as its ``init`` and inside a teleported body).
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import AGuarded, Mark, Marker, Spin, cooperative, ok_body

import nu
import nustd.pool as protocol
from nu.lang import ScalarQuery
from nustd.pool import PoolClosed, UnknownHandle, Unsupported
from nustd.pool.pools import mp, tasks
from nustd.pool.pools.tasks import TaskPool, TaskPoolRef


if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from nu.lang.runtime import Runtime


pytestmark = pytest.mark.timeout(60)

EX = tasks.Pool()


def keeper() -> tuple[list, Callable]:
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


class Deaf(ScalarQuery):
    """Swallows every cancel and keeps sleeping until ``seconds`` have passed."""

    def __init__(self, seconds: float) -> None:
        super().__init__()
        self._seconds = seconds

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            raise NotImplementedError

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            deadline = time.monotonic() + self._seconds
            while time.monotonic() < deadline:
                try:
                    await asyncio.sleep(0.01)
                except asyncio.CancelledError:
                    pass

        return athunk


# --- limit and pending --------------------------------------------------------------


async def test_limit_keeps_tasks_pending_and_each_revocable(tmp_path):
    seen, keep = keeper()
    marks = [tmp_path / f"m{i}" for i in range(3)]
    await nu.arun(
        tasks.pool(
            limit=1,
            body=nu.let(
                lambda a, b, c: nu.Sequential(
                    keep(EX.status(b)),
                    keep(EX.status(c)),
                    keep(EX.revoke(c)),
                    keep(EX.wait(a, 5)),
                    keep(EX.wait(b, 5)),
                    keep(EX.status(c)),
                ),
                a=EX.dispatch(nu.Sequential(nu.Delay(0.1), Mark(str(marks[0]), "a"))),
                b=EX.dispatch(Mark(str(marks[1]), "b")),
                c=EX.dispatch(Mark(str(marks[2]), "c")),
            ),
        )
    )
    b_before, c_before, revoked, a_end, b_end, c_end = seen
    assert (b_before.state, c_before.state) == ("pending", "pending")
    assert revoked is True
    assert (a_end.exit, b_end.exit, c_end.exit) == ("ok", "ok", "revoked")
    assert b_end.started_at >= a_end.ended_at - 0.01
    assert [m.exists() for m in marks] == [True, True, False]


async def test_cancel_and_stop_on_a_pending_task_end_it_before_it_starts(tmp_path):
    seen, keep = keeper()
    ran = tmp_path / "ran"
    await nu.arun(
        tasks.pool(
            limit=1,
            body=nu.let(
                lambda blocker, b, c: nu.Sequential(
                    EX.cancel(b), keep(EX.wait(b, 5)), keep(EX.stop(c, 1.0)), EX.interrupt(blocker)
                ),
                blocker=EX.dispatch(cooperative()),
                b=EX.dispatch(Mark(str(ran), "b")),
                c=EX.dispatch(Mark(str(ran), "c")),
            ),
        )
    )
    cancelled, stopped = seen
    assert (cancelled.exit, cancelled.started_at) == ("cancelled", None)
    assert (stopped.exit, stopped.started_at) == ("stopped", None)
    assert not ran.exists()


# --- isolation of errors, and its limits ------------------------------------------------


async def test_an_error_in_one_task_leaves_its_siblings_running():
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            body=nu.let(
                lambda a, b: nu.Sequential(
                    keep(EX.wait(b, 5)), keep(EX.status(a)), EX.interrupt(a), keep(EX.wait(a, 5))
                ),
                a=EX.dispatch(cooperative()),
                b=EX.dispatch(nu.Sequential(nu.Delay(0.05), nu.Div(1, 0))),
            ),
        )
    )
    failed, sibling, sibling_end = seen
    assert failed.exit == "failed"
    assert isinstance(failed.error, ZeroDivisionError)
    assert sibling.state == "running"
    assert sibling_end.exit == "interrupted"


async def test_a_body_that_blocks_the_loop_stalls_its_siblings():
    # Documented: no isolation. A sync body holds the loop, so a sibling's
    # 50 ms sleep cannot finish before the spin does.
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            body=nu.let(
                lambda spin, nap: nu.Sequential(keep(EX.wait(nap, 5)), keep(EX.wait(spin, 5))),
                spin=EX.dispatch(Spin(0.5)),
                nap=EX.dispatch(ok_body()),
            ),
        )
    )
    nap, spin = seen
    assert nap.exit == spin.exit == "ok"
    assert nap.ended_at >= spin.ended_at


# --- a body that swallows its cancel ----------------------------------------------------


async def test_a_body_that_swallows_cancel_stays_stopping_and_the_close_records_it_lost():
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            grace=0.5,
            body=nu.let(
                lambda h: nu.Sequential(keep(EX.at), keep(h), nu.Delay(0.1), keep(EX.stop(h, 0.3))),
                h=EX.dispatch(Deaf(2.0)),
            ),
        )
    )
    group, handle, after_stop = seen
    assert after_stop.state == "stopping", after_stop
    assert after_stop.alive
    closed = group.status(handle)
    assert (closed.state, closed.exit) == ("ended", "lost")


# --- strict ---------------------------------------------------------------------------


@pytest.mark.parametrize("strict", [True, False])
async def test_strict_refuses_a_body_that_could_not_cross(tmp_path, strict):
    out = tmp_path / "out"
    body = Mark(str(out), nu.Literal(threading.Lock()))
    tree = tasks.pool(strict=strict, body=nu.let(lambda h: EX.wait(h, 5), h=EX.dispatch(body)))
    if strict:
        with pytest.raises(Exception, match=r"(?i)pickle|lock"):
            await nu.arun(tree)
        assert not out.exists()
    else:
        await nu.arun(tree)
        assert "lock" in out.read_text()


# --- context --------------------------------------------------------------------------


async def test_tasks_see_the_provide_site_context_never_the_dispatchers(tmp_path):
    out = tmp_path / "label"
    probe = Mark(str(out), nu.GetAttr(nu.FabricRef(Marker), "label"))
    await nu.arun(
        nu.Provide(
            Marker,
            kwargs={"label": "site"},
            body=tasks.pool(
                body=nu.Provide(
                    Marker,
                    kwargs={"label": "caller"},
                    body=nu.let(lambda h: EX.wait(h, 5), h=EX.dispatch(probe)),
                )
            ),
        )
    )
    assert out.read_text() == "site"


async def test_every_task_sees_what_init_bound(tmp_path):
    outs = [tmp_path / f"o{i}" for i in range(2)]
    _, keep = keeper()
    init = nu.Provide(Marker, kwargs={"label": "init"})
    await nu.arun(
        tasks.pool(
            ctx=init,
            body=nu.let(
                lambda a, b: nu.Sequential(keep(EX.wait(a, 5)), keep(EX.wait(b, 5))),
                a=EX.dispatch(Mark(str(outs[0]), nu.GetAttr(nu.FabricRef(Marker), "label"))),
                b=EX.dispatch(Mark(str(outs[1]), nu.GetAttr(nu.FabricRef(Marker), "label"))),
            ),
        )
    )
    assert [o.read_text() for o in outs] == ["init", "init"]


async def test_a_task_does_not_see_the_group_that_runs_it(tmp_path):
    out = tmp_path / "out"
    await nu.arun(
        tasks.pool(
            body=nu.let(
                lambda h: EX.wait(h, 5),
                h=EX.dispatch(Mark(str(out), nu.FabricRef(TaskPool).exists())),
            )
        )
    )
    assert out.read_text() == "False"


# --- tags -----------------------------------------------------------------------------


async def test_two_tagged_groups_are_addressed_apart():
    seen, keep = keeper()
    io, cpu = tasks.Pool("io"), tasks.Pool("cpu")
    await nu.arun(
        tasks.pool(
            name="io",
            tags=("io",),
            body=tasks.pool(
                name="cpu",
                tags=("cpu",),
                body=nu.Sequential(keep(io.dispatch(ok_body())), keep(cpu.dispatch(ok_body()))),
            ),
        )
    )
    assert [h["pool"] for h in seen] == ["io", "cpu"]
    assert seen[0]["owner"] != seen[1]["owner"]


# --- gates ----------------------------------------------------------------------------


async def test_kill_it_lacks_raises_at_build_and_at_run():
    handle = nu.Literal({"kind": "tasks", "run": "tasks:x:r0", "carrier": "tasks:x:c0"})
    with pytest.raises(Unsupported):
        EX.kill(handle)
    with pytest.raises(Unsupported):
        protocol.Kill(TaskPoolRef(), handle)
    with pytest.raises(Unsupported):
        await nu.arun(tasks.pool(body=protocol.Kill(nu.FabricRef(TaskPool), handle)))


def test_the_sync_runner_is_refused():
    with pytest.raises(Exception, match="async"):
        nu.run(tasks.pool(body=tasks.dispatch(ok_body())))


async def test_a_closed_group_refuses_dispatch():
    group = TaskPool(name="closed")
    await group.asetup(nu.lang.runtime.Context())
    await group.acleanup()
    with pytest.raises(PoolClosed):
        await group.adispatch(ok_body())


async def test_a_carrier_handle_is_refused_until_held_carriers_exist():
    group = TaskPool()
    await group.asetup(nu.lang.runtime.Context())
    try:
        with pytest.raises(NotImplementedError, match="held carriers"):
            await group.ainterrupt(group.ids.carrier("tasks"))
    finally:
        await group.acleanup()


# --- by handle ------------------------------------------------------------------------


def _dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])  # noqa: S603 - this interpreter
    proc.wait()
    return proc.pid


def test_probe_reads_lost_when_the_owner_process_is_gone():
    group = TaskPool()
    handle = {**group.ids.run(group.ids.carrier("tasks")), "owner_pid": _dead_pid()}
    status = TaskPool.probe(handle)
    assert (status.state, status.exit) == ("ended", "lost")


def test_probe_refuses_a_task_its_live_owner_holds():
    group = TaskPool()
    handle = group.ids.run(group.ids.carrier("tasks"))
    assert handle["owner_pid"] == os.getpid()
    with pytest.raises(UnknownHandle):
        TaskPool.probe(handle)


async def test_status_by_handle_through_the_module_op():
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            body=nu.let(
                lambda h: nu.Sequential(keep(EX.wait(h, 5)), keep(tasks.status(h))),
                h=EX.dispatch(ok_body()),
            )
        )
    )
    assert seen[1].exit == "ok"


def test_handles_are_json_safe():
    group = TaskPool(name="j")

    async def go() -> dict:
        await group.asetup(nu.lang.runtime.Context())
        try:
            return await group.adispatch(ok_body())
        finally:
            await group.acleanup()

    handle = asyncio.run(go())
    assert json.loads(json.dumps(handle)) == handle
    assert handle["run"].startswith(f"tasks:{group.ids.owner}:r")
    assert handle["pool"] == "j"


# --- nested in an mp worker ---------------------------------------------------------------


def _eventually(path: Path, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return True
        time.sleep(0.05)
    return path.exists()


@pytest.mark.slow
async def test_a_group_as_an_mp_workers_init_serves_every_body_and_closes_with_it(tmp_path):
    ran, fin = tmp_path / "ran", tmp_path / "finally"
    seen, keep = keeper()
    resident = tasks.dispatch(AGuarded(str(fin), 60))
    quick = nu.let(lambda h: tasks.wait(h, 5), h=tasks.dispatch(Mark(str(ran), "ran")))
    await nu.arun(
        mp.pool(
            name="nest-init",
            grace=3.0,
            ctx=tasks.pool(name="inner", grace=0.5),
            body=nu.let(
                lambda w: nu.Sequential(
                    keep(mp.teleport(quick, w)),
                    keep(mp.teleport(resident, w)),
                    nu.Delay(0.2),
                    keep(mp.stop(w)),
                ),
                w=mp.launch(),
            ),
        )
    )
    quick_status, handle, worker = seen
    assert quick_status.exit == "ok"
    assert ran.read_text() == "ran"
    assert (handle["kind"], handle["pool"]) == ("tasks", "inner")
    assert worker.cause == "stopped"
    assert _eventually(fin), "the worker's close did not end its tasks"


@pytest.mark.slow
async def test_cancelling_the_outer_teleport_closes_a_group_in_the_body(tmp_path):
    fins = [tmp_path / f"f{i}" for i in range(2)]
    inner = tasks.pool(
        name="inner",
        grace=0.5,
        body=nu.Sequential(
            tasks.dispatch(AGuarded(str(fins[0]), 60)),
            tasks.dispatch(AGuarded(str(fins[1]), 60)),
            nu.Delay(60),
        ),
    )
    started = time.monotonic()
    await nu.arun(
        mp.pool(
            name="nest-body",
            grace=3.0,
            body=nu.let(lambda w: nu.Race(mp.teleport(inner, w), nu.Delay(1.0)), w=mp.launch()),
        )
    )
    assert time.monotonic() - started < 30
    assert all(_eventually(f) for f in fins), "the cancel did not reach the inner tasks"
