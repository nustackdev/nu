"""Compositions around the cluster pool (task-199 hunt-nest).

- nested-mp-sweep-on-kill: ``kill`` of an actor whose run holds an mp pool
  sweeps the subprocesses the mp bodies started. Ray's worker SIGKILLs its
  direct children (the mp carriers) as it exits unless told not to, which
  would skip their parent watch and exit sweep; the pool's actors turn
  that off, keeping a value the user set. A subprocess the body starts
  itself still ends with the actor.
- raycluster-shared-shutdown: two ``RayCluster`` brackets in one process (two
  tasks-pool runs, or two siblings under ``Parallel``): the first to close
  leaves Ray up for the other's live pool.
- cut-teardown-reads-stopped: a carrier ``stop`` whose ctx teardown overruns
  the shutdown budget while awaiting (an mp pool as the ctx, closing a
  carrier that is slow to tear down) is cut by the actor's own deadline and
  recorded ``killed``, as mp records a stop it had to force.
"""

from __future__ import annotations

import ast
import asyncio
import os
import signal
import subprocess
import sys
import textwrap
import time
from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import Mark
from _support.pool_carriers import DeafSlowTouch, Sleeper
from _support.pool_cases.case_cluster import ensure_ray, ray_mode

import nu
from nustd.pool.pools import cluster, mp


if TYPE_CHECKING:
    from collections.abc import Callable


pytestmark = [pytest.mark.ray, pytest.mark.timeout(180)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    if ray_mode() == "cluster":
        # The actors run as the cluster daemons' user on other hosts: their
        # processes cannot be inspected or signalled from here, and a private
        # subprocess driver has no place on a shared cluster.
        pytest.skip("needs a private local Ray (tier A)")
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


facade = cluster.Pool()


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
        time.sleep(0.1)
    return check()


def gone(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


async def test_kill_of_an_actor_sweeps_the_subprocesses_of_an_mp_pool_nested_in_it(tmp_path):
    spot = tmp_path / "pid"
    nested = mp.pool(
        name="inray",
        grace=1.0,
        body=nu.Sequential(
            mp.dispatch(nu.Sequential(Mark(str(spot), Sleeper(600)), nu.Delay(600))),
            nu.Delay(600),
        ),
    )
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def started(path: str) -> object:
        assert eventually(lambda: spot.exists() and spot.read_text().strip().isdigit(), 60)
        return int(spot.read_text())

    await nu.arun(
        cluster.pool(
            name="nest-kill",
            grace=2.0,
            body=nu.let(
                lambda w: nu.let(
                    lambda h: nu.Sequential(
                        keep(started(str(spot))), facade.kill(w), keep(facade.wait(h, 20))
                    ),
                    h=facade.dispatch(nested, w),
                ),
                w=facade.launch(),
            ),
        )
    )
    pid, run = seen
    assert run.exit == "killed"
    try:
        swept = await asyncio.to_thread(eventually, lambda: gone(pid), 15)
    finally:
        if not gone(pid):
            os.kill(pid, signal.SIGKILL)
    assert swept, "a subprocess of an mp body nested in a killed actor outlived it"


@pytest.mark.parametrize("route", ["kill", "stop"])
async def test_a_subprocess_a_cluster_body_starts_still_ends_with_its_actor(tmp_path, route):
    spot = tmp_path / "pid"
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def started(path: str) -> object:
        assert eventually(lambda: spot.exists() and spot.read_text().strip().isdigit(), 60)
        return int(spot.read_text())

    end = facade.kill if route == "kill" else facade.stop
    await nu.arun(
        cluster.pool(
            name="nest-plain",
            grace=2.0,
            body=nu.let(
                lambda w: nu.let(
                    lambda h: nu.Sequential(
                        keep(started(str(spot))), end(w), keep(facade.wait(h, 20))
                    ),
                    h=facade.dispatch(
                        nu.Sequential(Mark(str(spot), Sleeper(600)), nu.Delay(600)), w
                    ),
                ),
                w=facade.launch(),
            ),
        )
    )
    pid, _ = seen
    try:
        swept = await asyncio.to_thread(eventually, lambda: gone(pid), 15)
    finally:
        if not gone(pid):
            os.kill(pid, signal.SIGKILL)
    assert swept, f"a subprocess the body started outlived its actor's {route}"


_ENV = textwrap.dedent(
    """
    import asyncio, json, os, sys
    import ray
    import nu
    from nustd.pool.pools import cluster

    env = json.loads(sys.argv[2])
    ray.init(address=sys.argv[1], logging_level=30, runtime_env={"env_vars": env} if env else None)
    out = []

    @nu.host(base=nu.lang.ScalarQuery)
    def read(_):
        return [os.environ.get(k) for k in ("NU_T199_MINE", "RAY_kill_child_processes_on_worker_exit")]

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def note(value):
        out.append(value)

    f = cluster.Pool()
    asyncio.run(nu.arun(cluster.pool(name="envs", grace=2.0, body=nu.let(
        lambda w: note(f.teleport(read(nu.Literal(0)), w)), w=f.launch()))))
    print(repr(out[0]), flush=True)
    ray.shutdown()
    """
)


@pytest.mark.parametrize(
    ("env", "want"),
    [
        ({}, [None, "0"]),
        ({"NU_T199_MINE": "x"}, ["x", "0"]),
        ({"NU_T199_MINE": "x", "RAY_kill_child_processes_on_worker_exit": "1"}, ["x", "1"]),
    ],
)
async def test_the_actors_keep_the_jobs_env_vars_and_a_child_kill_value_the_user_set(env, want):
    import json

    import ray

    address = str(ray.get_runtime_context().gcs_address)
    done = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-c", _ENV, address, json.dumps(env)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = [ln for ln in done.stdout.splitlines() if ln.startswith("[")]
    assert lines, done.stderr[-2000:]
    assert ast.literal_eval(lines[-1]) == want


_BRACKET_LOCAL = textwrap.dedent(
    """
    import asyncio, os, signal, sys, time
    import nu
    from nu.lang.runtime import Context
    from nustd.pool.pools.cluster import ActorPool, RayCluster

    bracket = RayCluster(
        address="local", include_dashboard=False, num_cpus=2, logging_level=30,
        runtime_env={"env_vars": {"NU_T199_MINE": "x"}},
    )
    bracket.setup(None)

    @nu.host(base=nu.lang.ScalarQuery)
    def spawn(_):
        import subprocess
        # Its own session: only the worker's child kill reaches it, not its group's end.
        child = subprocess.Popen(["sleep", "120"], start_new_session=True)
        return [os.environ.get("NU_T199_MINE"), child.pid]

    async def main():
        pool = ActorPool(name="bracket-local", grace=2.0)
        await pool.asetup(Context())
        try:
            own_env = "runtime_env" in pool._options("n")
            w = await pool.alaunch()
            mine, pid = await pool.ateleport(spawn(nu.Literal(0)), w)
            await pool.akill(w)
            return own_env, mine, pid
        finally:
            await pool.acleanup()

    own_env, mine, pid = asyncio.run(main())
    bracket.cleanup()
    time.sleep(3)
    try:
        os.kill(pid, signal.SIGKILL)
        survived = True
    except ProcessLookupError:
        survived = False
    print(repr([own_env, mine, survived]), flush=True)
    """
)


async def test_a_ray_cluster_that_starts_ray_turns_child_kill_off_with_no_actor_runtime_env():
    """An actor runtime env costs Ray's prestarted workers (each launch ~0.2 s more)."""
    done = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-c", _BRACKET_LOCAL],
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = [ln for ln in done.stdout.splitlines() if ln.startswith("[")]
    assert lines, done.stderr[-2000:]
    own_env, mine, survived = ast.literal_eval(lines[-1])
    assert not own_env, "the actors still carry a runtime env of their own"
    assert mine == "x", "the job lost the user's runtime env"
    assert survived, "the killed actor's worker still killed its children"


_SHARED = textwrap.dedent(
    """
    import asyncio, sys
    import nu
    from nu.context import Provide
    from nustd.pool.pools import cluster

    marks = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def note(label):
        marks.append(label)

    def side(tag, hold):
        f = cluster.Pool()
        return Provide(cluster.RayCluster, kwargs={"address": sys.argv[1], "logging_level": 30},
            body=cluster.pool(name=tag, grace=2.0, body=nu.let(
                lambda w: nu.Sequential(f.teleport(nu.Delay(hold), w), note(tag)),
                w=f.launch())))

    try:
        asyncio.run(asyncio.wait_for(nu.arun(nu.Parallel(side("short", 0.5), side("long", 5.0))), 40))
    except asyncio.TimeoutError:
        marks.append("hang")
    import ray
    marks.append(ray.is_initialized())  # the last to close shut it down
    print(repr(marks), flush=True)
    """
)


async def test_two_ray_cluster_brackets_in_one_process_do_not_shut_ray_down_under_each_other():
    import ray

    address = str(ray.get_runtime_context().gcs_address)
    done = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-c", _SHARED, address],
        capture_output=True,
        text=True,
        timeout=120,
    )
    lines = [ln for ln in done.stdout.splitlines() if ln.startswith("[")]
    assert lines, done.stderr[-2000:]
    marks = ast.literal_eval(lines[-1])
    assert marks == ["short", "long", False], f"the long side's teleport never came back: {marks}"


async def test_a_ray_cluster_bracket_leaves_a_ray_it_did_not_start_up():
    import ray

    assert ray.is_initialized()
    await nu.arun(
        nu.Provide(
            cluster.RayCluster,
            kwargs={"address": "local"},
            body=cluster.pool(
                name="theirs",
                grace=2.0,
                body=nu.let(lambda w: facade.teleport(nu.Literal(1), w), w=facade.launch()),
            ),
        )
    )
    assert ray.is_initialized()


async def test_a_stop_that_cuts_the_ctx_teardown_reads_killed(tmp_path):
    torn, spot = tmp_path / "torn", tmp_path / "pid"
    slow = nu.Provide(DeafSlowTouch, kwargs={"path": str(torn), "seconds": 10.0})
    ctx = mp.pool(name="inner", grace=5.0, ctx=slow)
    run = nu.Sequential(Mark(str(spot), nu.Literal(1)), nu.Delay(600))
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def started(path: str) -> object:
        return eventually(spot.exists, 60)

    await nu.arun(
        cluster.pool(
            name="nest-cut",
            grace=2.0,
            body=nu.let(
                lambda w: nu.let(
                    lambda h: nu.Sequential(keep(started(str(spot))), keep(facade.stop(w))),
                    h=facade.dispatch(nu.Sequential(mp.dispatch(run), nu.Delay(600)), w),
                ),
                w=facade.launch(ctx=ctx),
            ),
        )
    )
    up, ended = seen
    assert up
    assert not torn.exists(), "the teardown finished: no cut to record"
    assert ended.cause == "killed"
