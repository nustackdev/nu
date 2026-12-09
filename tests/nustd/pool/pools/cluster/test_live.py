"""The cluster pool on the live cluster (tier B, ``NU_TEST_RAY=cluster``), over Ray Client.

Carriers placed on both nodes take every verb; a driver that dies takes its
non-detached actors with it, through Ray Client too; a detached actor
outlives its driver and a fresh driver reaps it by handle.

Run from the grid path of a worktree whose venv has the daemons' Ray (see
``_support.pool_cases.case_cluster``), with ``-m ray_cluster``.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import sys
import textwrap
import time
from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import Marker, cooperative
from _support.pool_cases.case_cluster import SESSION_TRIES, Hostname, ensure_ray, runtime_env

import nu
from nustd.pool import CarrierHandle, as_handle
from nustd.pool.pools import cluster
from nustd.pool.pools.cluster import ActorPool, CarrierGone


if TYPE_CHECKING:
    from collections.abc import Callable


pytestmark = [pytest.mark.ray_cluster, pytest.mark.timeout(300)]

ADDRESS = os.environ.get("NU_TEST_RAY_ADDRESS", "ray://10.0.0.1:10001")


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray("cluster")
    if not ok:
        pytest.skip(why)


def keeper() -> tuple[list, Callable]:
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


def on_cluster(body: nu.Nu) -> nu.Nu:
    """``body`` inside the ``RayCluster`` binding, so handles carry the client address."""
    return nu.Provide(cluster.RayCluster, kwargs={"address": ADDRESS}, body=body)


def eventually(check: Callable[[], bool], timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.5)
    return False


async def test_carriers_on_red_and_blue_take_every_verb():
    red, blue = cluster.Pool("red"), cluster.Pool("blue")
    seen, keep = keeper()
    verbs = nu.let(
        lambda r, b: nu.Sequential(
            keep(red.teleport(Hostname(), r)),
            keep(blue.teleport(Hostname(), b)),
            nu.let(
                lambda hr, hb: nu.Sequential(
                    nu.Delay(0.5),
                    red.interrupt(hr),
                    blue.cancel(hb),
                    keep(red.wait(hr, 30)),
                    keep(blue.wait(hb, 30)),
                ),
                hr=red.dispatch(cooperative(), r),
                hb=blue.dispatch(cooperative(), b),
            ),
            keep(red.stop(r, 5.0)),
            blue.kill(b),
            keep(blue.wait(b, 30)),
        ),
        r=red.launch(),
        b=blue.launch(),
    )
    tree = on_cluster(
        cluster.pool(
            name="live-red",
            node="red",
            tags=("red",),
            body=cluster.pool(name="live-blue", node="blue", tags=("blue",), body=verbs),
        )
    )
    await nu.arun(tree)
    host_r, host_b, run_r, run_b, carrier_r, carrier_b = seen
    assert (host_r, host_b) == ("red", "blue")
    assert (run_r.exit, run_b.exit) == ("interrupted", "cancelled")
    assert (carrier_r.state, carrier_r.cause) == ("ended", "stopped")
    assert (carrier_b.state, carrier_b.cause) == ("ended", "killed")
    assert carrier_r.handle["address"] == ADDRESS


_DRIVER = textwrap.dedent(
    """
    import asyncio, json, sys, time
    import ray
    import nu
    from nustd.pool.pools import cluster
    address, env, detached = sys.argv[1], json.loads(sys.argv[2]), sys.argv[3] == "1"
    ray.init(address=address, runtime_env=env, logging_level="WARNING")
    facade = cluster.Pool()

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def say(handle):
        print(json.dumps(handle), flush=True)
        time.sleep(3600)  # never returns; the parent kills this process

    asyncio.run(nu.arun(nu.Provide(cluster.RayCluster, kwargs={"address": address},
        body=cluster.pool(name="orphan", node="blue", detached=detached,
            body=nu.let(lambda w: say(w), w=facade.launch())))))
    """
)


def _launch_once(detached: bool) -> CarrierHandle | None:
    proc = subprocess.Popen(  # noqa: S603 - this interpreter, a fixed script
        [
            sys.executable,
            "-c",
            _DRIVER,
            ADDRESS,
            json.dumps(runtime_env()),
            "1" if detached else "0",
        ],
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        line = ""
        while not line.startswith("{"):
            line = proc.stdout.readline()  # type: ignore[union-attr]
            if not line:
                return None
        return as_handle(json.loads(line))
    finally:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(30)


def _driver_launches(detached: bool) -> CarrierHandle:
    """A separate Ray Client driver launches an actor on blue, prints its handle, is SIGKILLed.

    Tried ``SESSION_TRIES`` times: the cluster's client server now and then
    fails to start a session for a new client (see ``session_failed``), which
    is the server's, not the pool's.
    """
    for _ in range(SESSION_TRIES):
        handle = _launch_once(detached)
        if handle is not None:
            return handle
    msg = f"the driver ended {SESSION_TRIES} times before printing a handle"
    raise RuntimeError(msg)


def _in_fresh_driver(script: str, *args: str) -> None:
    """Run ``script`` in a fresh interpreter, ``SESSION_TRIES`` times at most, for the same reason."""
    for attempt in range(SESSION_TRIES):
        done = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
            [sys.executable, "-c", script, *args],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        if done.returncode == 0:
            return
        if attempt == SESSION_TRIES - 1:
            raise AssertionError(done.stderr[-2000:])


async def test_a_client_driver_that_dies_takes_its_actors():
    handle = await asyncio.to_thread(_driver_launches, False)
    assert handle["address"] == ADDRESS
    # Ray Client keeps a dead client's session for its reconnect grace (30 s by default).
    assert await asyncio.to_thread(
        eventually, lambda: ActorPool.probe(handle).state == "ended", 180
    )


_REAP = textwrap.dedent(
    """
    import json, sys
    import nu
    from nustd.pool.pools import cluster
    handle = json.loads(sys.argv[1])
    nu.run(cluster.kill(nu.Literal(handle)))
    """
)


async def test_a_detached_actor_outlives_its_client_driver_and_a_fresh_one_reaps_it():
    handle = await asyncio.to_thread(_driver_launches, True)
    try:
        await asyncio.sleep(5.0)
        assert ActorPool.probe(handle).state == "running"
        await asyncio.to_thread(_in_fresh_driver, _REAP, json.dumps(handle))
        assert await asyncio.to_thread(
            eventually, lambda: ActorPool.probe(handle).state == "ended", 60
        )
    finally:
        ActorPool.reap(handle)  # never leave a detached actor behind


async def test_a_pool_under_a_bare_client_init_issues_handles_a_fresh_driver_reaps():
    # The test process's own session is a bare ray.init("ray://..."), no RayCluster bound.
    pool = ActorPool(name="bare", grace=2.0)
    await pool.asetup(None)  # type: ignore[arg-type]
    try:
        handle = await pool.alaunch()
        assert handle["address"] == ADDRESS
        await asyncio.to_thread(_in_fresh_driver, _REAP, json.dumps(handle))
        status = await pool.await_exit(handle, 60)
        assert (status.state, status.cause) == ("ended", "crashed")
    finally:
        await pool.acleanup()


class _NeverLoads:
    """A value that pickles and fails to load anywhere."""

    def __reduce__(self) -> tuple:
        return int, ("not a number",)


@nu.host(base=nu.lang.ScalarQuery)
def error_of(err: object) -> object:
    return getattr(err, "exception", err)


def unloadable() -> nu.Nu:
    bad = _NeverLoads()

    @nu.host(base=nu.lang.ScalarQuery)
    def reads_bad() -> object:
        return bad is not None

    return reads_bad()


async def test_what_cannot_load_on_the_actor_fails_its_own_run_and_keeps_the_client_connection():
    """A term or a ctx that cannot load fails its own launch or run with the load error, at once.

    Ray Client's server loads every call argument on the way, outside its
    error handling: one that failed to load there broke the client's
    connection (the teleport read ``CarrierGone`` after ~12 s, or hung).
    """
    pool = cluster.Pool("unloadable")
    seen, keep = keeper()

    def caught(term: nu.Nu) -> nu.Nu:
        return nu.TryCatch(term, catch=lambda err: error_of(err))

    started = time.monotonic()
    await nu.arun(
        cluster.pool(
            name="unloadable",
            grace=2.0,
            body=nu.let(
                lambda w: nu.Sequential(
                    keep(caught(pool.teleport(unloadable(), w))),
                    keep(nu.let(lambda h: pool.wait(h, 20), h=pool.dispatch(unloadable(), w))),
                    keep(
                        caught(pool.launch(ctx=nu.Provide(Marker, kwargs={"label": _NeverLoads()})))
                    ),
                    keep(nu.Timeout(20, pool.teleport(nu.Add(1, 1), w), on_timeout="wedged")),
                ),
                w=pool.launch(),
            ),
        )  # type: ignore[arg-type]
    )
    teleported, dispatched, launched, again = seen
    assert isinstance(teleported, ValueError), f"{type(teleported).__name__}: {teleported}"
    assert "not a number" in str(teleported)
    assert (dispatched.state, dispatched.exit) == ("ended", "failed"), dispatched
    assert "not a number" in str(dispatched.error), dispatched
    assert isinstance(launched, CarrierGone), f"{type(launched).__name__}: {launched}"
    assert launched.cause == "init_failed", launched
    assert "not a number" in str(launched), launched
    assert again == 2, again
    assert time.monotonic() - started < 60
