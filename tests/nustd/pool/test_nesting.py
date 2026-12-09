"""Pools nest: one opened inside another's carrier, runs dispatched into it.

The matrix: tasks inside an mp carrier (as its ``ctx`` and inside a run),
threads inside an mp carrier, tasks inside a cluster actor, and an mp pool
inside a cluster actor. Each dispatches runs, interrupts one, and ends the
outer by cancel, stop or kill, then checks nothing is left behind. The
conformance suite holds every pool to the ctx form; this file is the
cross-pool matrix.

The rules under test:
- a nested pool is closed by its bracket, so ending the outer ends it;
- an interrupt does not cascade: the inner runs have their own signals;
- a cancel does cascade, because cancelling a body unwinds its bracket.
"""

from __future__ import annotations

import ast
import asyncio
import os
import time
from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import AGuarded, Mark, polling
from _support.pool_cases.case_cluster import ensure_ray, ray_mode

import nu
from nustd.pool import as_handle, ops
from nustd.pool.pools import cluster, mp, tasks, threads


if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


pytestmark = pytest.mark.timeout(120)


def keeper() -> tuple[list, Callable]:
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


def eventually(check: Callable[[], bool], timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.05)
    return check()


def group_gone(pgid: int) -> bool:
    """No process is left in the process group ``pgid``."""
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


def interrupt_one(module: object, fin: Path, out: Path) -> nu.Nu:
    """Dispatch a polling child and a guarded one, interrupt the first, write its Status to ``out``."""
    dispatch, interrupt, wait = module.dispatch, module.interrupt, module.wait  # type: ignore[attr-defined]
    return nu.let(
        lambda a, b: nu.Sequential(interrupt(a), Mark(str(out), wait(a, 10))),
        a=dispatch(polling()),
        b=dispatch(AGuarded(str(fin), 60)),
    )


# --- tasks inside mp -------------------------------------------------------------------


@pytest.mark.slow
async def test_tasks_in_an_mp_carriers_ctx_then_the_outer_is_killed(tmp_path):
    fin, out = tmp_path / "finally", tmp_path / "child"
    seen, keep = keeper()
    await nu.arun(
        mp.pool(
            name="nest-tasks-ctx",
            grace=3.0,
            ctx=tasks.pool(name="inner", grace=0.5),
            body=nu.let(
                lambda w: nu.Sequential(
                    keep(w),
                    mp.teleport(interrupt_one(tasks, fin, out), w),
                    mp.kill(w),
                    keep(mp.wait(w, 10)),
                ),
                w=mp.launch(),
            ),
        )
    )
    carrier, ended = seen
    child = out.read_text()
    assert "'kind': 'tasks'" in child
    assert "'pool': 'inner'" in child
    assert "exit='interrupted'" in child
    assert ended.cause == "killed"
    assert eventually(lambda: group_gone(carrier["pgid"])), "the killed carrier left processes"


@pytest.mark.slow
async def test_tasks_in_an_mp_body_then_the_outer_is_cancelled(tmp_path):
    fin, out = tmp_path / "finally", tmp_path / "child"
    inner = tasks.pool(
        name="inner",
        grace=0.5,
        body=nu.Sequential(
            interrupt_one(tasks, fin, out),
            nu.Delay(60),
        ),
    )
    seen, keep = keeper()
    started = time.monotonic()
    await nu.arun(
        mp.pool(
            name="nest-tasks-body",
            grace=3.0,
            body=nu.let(
                lambda w: nu.Sequential(keep(w), nu.Race(mp.teleport(inner, w), nu.Delay(2.0))),
                w=mp.launch(),
            ),
        )
    )
    (carrier,) = seen
    assert time.monotonic() - started < 30
    assert "exit='interrupted'" in out.read_text()
    assert eventually(fin.exists), "cancelling the outer did not close the inner pool"
    assert eventually(lambda: group_gone(carrier["pgid"])), "the pool's close left processes"


@pytest.mark.slow
async def test_an_interrupt_on_the_outer_run_does_not_reach_the_inner_runs(tmp_path):
    outer_done, inner_done = tmp_path / "outer", tmp_path / "inner"
    child = nu.Sequential(polling(), Mark(str(inner_done), "ended"))
    outer = nu.Sequential(
        tasks.dispatch(child), ops.until_interrupted(), Mark(str(outer_done), "ended")
    )
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def outer_ended_alone(path: str) -> bool:
        assert eventually(outer_done.exists, 10)
        time.sleep(0.5)
        return not inner_done.exists()

    await nu.arun(
        mp.pool(
            name="nest-cascade",
            grace=3.0,
            ctx=tasks.pool(name="inner", grace=2.0),
            body=nu.let(
                lambda w: nu.let(
                    lambda h: nu.Sequential(
                        nu.Delay(0.3),
                        mp.interrupt(h),
                        keep(mp.wait(h, 10)),
                        keep(outer_ended_alone(str(outer_done))),
                        keep(mp.stop(w)),
                    ),
                    h=mp.dispatch(outer, w),
                ),
                w=mp.launch(),
            ),
        )
    )
    task, alone, carrier = seen
    assert task.exit == "interrupted"
    assert alone, "the outer interrupt reached the inner task"
    assert carrier.cause == "stopped"
    assert eventually(inner_done.exists), "the carrier's stop did not close the inner pool"


# --- threads inside mp -----------------------------------------------------------------


@pytest.mark.slow
async def test_threads_in_an_mp_carriers_ctx_then_the_outer_is_stopped(tmp_path):
    fin, out = tmp_path / "finally", tmp_path / "child"
    seen, keep = keeper()
    child = nu.let(
        lambda a: nu.Sequential(threads.interrupt(a), Mark(str(out), threads.wait(a, 10))),
        a=threads.dispatch(polling()),
    )
    await nu.arun(
        mp.pool(
            name="nest-threads",
            grace=3.0,
            ctx=threads.pool(name="inner", limit=2, grace=0.5),
            body=nu.let(
                lambda w: nu.Sequential(
                    keep(w),
                    mp.teleport(child, w),
                    mp.dispatch(threads.dispatch(Mark(str(fin), "ran")), w),
                    keep(mp.stop(w)),
                ),
                w=mp.launch(),
            ),
        )
    )
    carrier, ended = seen
    status = out.read_text()
    assert "'kind': 'threads'" in status
    assert "'pool': 'inner'" in status
    assert "exit='interrupted'" in status
    assert ended.cause == "stopped"
    assert eventually(fin.exists)
    assert eventually(lambda: group_gone(carrier["pgid"])), "the stopped carrier left processes"


# --- inside a cluster actor ------------------------------------------------------------


def _ray() -> None:

    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


@pytest.mark.ray
async def test_tasks_in_a_cluster_actor_then_the_outer_is_killed(tmp_path):
    _ray()
    fin, out = tmp_path / "finally", tmp_path / "child"
    facade = cluster.Pool()
    inner = tasks.pool(name="inner", grace=0.5, body=interrupt_one(tasks, fin, out))
    seen, keep = keeper()
    await nu.arun(
        cluster.pool(
            name="nest-tasks",
            grace=2.0,
            body=nu.let(
                lambda w: nu.Sequential(
                    keep(w),
                    facade.teleport(inner, w),
                    facade.kill(w),
                    keep(facade.wait(w, 20)),
                ),
                w=facade.launch(),
            ),
        )
    )
    carrier, ended = seen
    assert "exit='interrupted'" in out.read_text()
    assert eventually(fin.exists), "the inner pool's close did not end its runs"
    assert ended.cause == "killed"
    assert cluster.ActorPool.probe(carrier).state == "ended"


@pytest.mark.ray
@pytest.mark.slow
async def test_an_mp_pool_in_a_cluster_actor_dies_with_the_actor(tmp_path):
    _ray()
    if ray_mode() == "cluster":
        pytest.skip(
            "the mp carrier's process group lives on the actor's node, as the daemons' user"
        )
    spot = tmp_path / "carrier"
    facade = cluster.Pool()
    nested = mp.pool(
        name="inray",
        grace=2.0,
        body=nu.let(lambda c: nu.Sequential(Mark(str(spot), c), nu.Delay(120)), c=mp.launch()),
    )
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def inner_carrier(path: str) -> object:
        assert eventually(lambda: spot.exists() and spot.read_text().startswith("{"), 60)
        return as_handle(ast.literal_eval(spot.read_text()))

    await nu.arun(
        cluster.pool(
            name="nest-mp",
            grace=2.0,
            body=nu.let(
                lambda w: nu.let(
                    lambda h: nu.Sequential(
                        keep(inner_carrier(str(spot))),
                        facade.kill(w),
                        keep(facade.wait(h, 20)),
                    ),
                    h=facade.dispatch(nested, w),
                ),
                w=facade.launch(),
            ),
        )
    )
    inner, task = seen
    assert task.exit == "killed"
    assert inner["kind"] == "mp"
    gone = await asyncio.to_thread(eventually, lambda: group_gone(inner["pgid"]), 30)
    assert gone, "an mp carrier outlived the actor that launched it"
