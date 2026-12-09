"""The cluster pool on a real Ray (tier A, ``NU_TEST_RAY=local``): its own edge cases.

The protocol itself is the conformance suite's (``tests/nustd/pool``).
Here: the cancel fix, a teleport as a run on its carrier, a body only a
kill reaches, an actor killed from outside, a carrier of the pool's own,
``limit`` counting held carriers, ctx, probe and reap by handle, owner
death, a detached actor outliving its driver, and a nested launch sharing
its parent's fate.
"""

from __future__ import annotations

import ast
import asyncio
import json
import os
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import AGuarded, Mark, Marker, Spin, cooperative, ok_body
from _support.pool_cases.case_cluster import ensure_ray, ray_mode

import nu
from nustd.pool import as_handle, carrier_of, ops
from nustd.pool.pools import cluster
from nustd.pool.pools.cluster import ActorPool, Cancelled, CarrierGone


if TYPE_CHECKING:
    from collections.abc import Callable


pytestmark = [pytest.mark.ray, pytest.mark.timeout(180)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


facade = cluster.Pool()


def keeper() -> tuple[list, Callable]:
    """A list and a host action that appends what it is given to it."""
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


@nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
def kill_from_outside(handle: object) -> None:
    """``ray.kill`` the actor the handle names, as someone other than its pool."""
    import ray

    ray.kill(ray.get_actor(handle["name"], namespace=handle["namespace"]), no_restart=True)  # type: ignore[index]


async def arun(body: nu.Nu, **knobs: object) -> None:
    await nu.arun(cluster.pool(name="edge", grace=2.0, body=body, **knobs))  # type: ignore[arg-type]


def on_carrier(body: nu.Nu, build: Callable[[object, object], nu.Nu]) -> nu.Nu:
    """``build(w, h)`` with ``w`` a held carrier and ``h`` ``body`` dispatched to it."""
    return nu.let(
        lambda w: nu.let(lambda h: build(w, h), h=facade.dispatch(body, w)), w=facade.launch()
    )


def eventually(check: Callable[[], bool], timeout: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.2)
    return False


# --- teleport and the cancel fix ------------------------------------------------------


async def test_teleport_yields_the_value_and_raises_the_body_error_as_itself():
    seen, keep = keeper()
    await arun(nu.let(lambda w: keep(facade.teleport(nu.Add(40, 2), w)), w=facade.launch()))
    assert seen == [42]
    with pytest.raises(ZeroDivisionError):
        await arun(nu.let(lambda w: facade.teleport(nu.Div(1, 0), w), w=facade.launch()))


async def test_a_term_holding_an_object_ref_reads_it_on_the_actor():
    """A ref in a term stays readable there: Ray serializes it with its owner's address."""
    import ray

    ref = ray.put([0, 1, 2, 3, 4])
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def read_ref() -> object:
        return ray.get(ref, timeout=10)

    await arun(
        nu.let(
            lambda w: keep(nu.Timeout(20, facade.teleport(read_ref(), w), on_timeout="hung")),
            w=facade.launch(),
        )
    )
    assert seen == [[0, 1, 2, 3, 4]]


async def test_cancelling_a_teleport_cancels_the_body_on_the_actor(tmp_path):
    fin = tmp_path / "finally"
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def written(path: str) -> object:
        return Path(path).exists()

    await arun(
        nu.let(
            lambda w: nu.Sequential(
                nu.Timeout(
                    0.5, keep(facade.teleport(AGuarded(str(fin), 60), w)), on_timeout=nu.Noop()
                ),
                nu.Delay(1.0),
                # Read while the pool is still up: its close would cancel the body anyway.
                keep(written(str(fin))),
                keep(facade.teleport(nu.Add(1, 1), w)),
            ),
            w=facade.launch(),
        )
    )
    # The remote coroutine saw the cancel and ran its finally; the actor serves on.
    assert seen == [True, 2]


@nu.host(base=nu.lang.ScalarQuery)
def run_on(status: object) -> object:
    """The handle of the run a carrier status names."""
    return status.run  # type: ignore[attr-defined]


async def test_a_teleport_is_a_run_on_its_carrier_and_a_cancel_of_it_raises_cancelled(tmp_path):
    fin = tmp_path / "finally"
    seen, keep = keeper()
    with pytest.raises(Cancelled):
        await arun(
            nu.let(
                lambda w: nu.Parallel(
                    keep(facade.teleport(AGuarded(str(fin), 60), w)),
                    nu.Sequential(
                        nu.Delay(0.5),
                        nu.let(
                            lambda r: nu.Sequential(keep(r), facade.cancel(r)),
                            r=run_on(facade.status(w)),
                        ),
                    ),
                ),
                w=facade.launch(),
            )
        )
    assert fin.read_text() == "finally ran"
    assert seen[0]["kind"] == "cluster" and "run" in seen[0]


async def test_a_teleport_to_a_killed_carrier_raises_carrier_gone_with_its_cause():
    _, keep = keeper()
    with pytest.raises(CarrierGone) as caught:
        await arun(
            nu.let(
                lambda w: nu.Sequential(facade.kill(w), keep(facade.teleport(nu.Add(1, 1), w))),
                w=facade.launch(),
            )
        )
    assert caught.value.cause == "killed"


# --- what reaches what -------------------------------------------------------------


async def test_a_sync_body_on_the_actor_is_reached_only_by_kill():
    seen, keep = keeper()
    await arun(
        on_carrier(
            Spin(60),
            lambda w, h: nu.Sequential(
                nu.Delay(0.3),
                facade.cancel(h),
                nu.Delay(1.5),
                keep(facade.status(h)),
                facade.kill(h),
                keep(facade.wait(h, 20)),
                keep(facade.status(w)),
            ),
        )
    )
    after_cancel, after_kill, carrier = seen
    assert after_cancel.alive, after_cancel
    assert (after_kill.state, after_kill.exit) == ("ended", "killed")
    assert (carrier.state, carrier.cause) == ("ended", "killed")


async def test_an_actor_killed_from_outside_reads_crashed_its_run_lost_its_queue_revoked():
    seen, keep = keeper()
    await arun(
        nu.let(
            lambda w: nu.let(
                lambda h, q: nu.Sequential(
                    nu.Delay(0.3),
                    kill_from_outside(w),
                    keep(facade.wait(w, 20)),
                    keep(facade.wait(h, 20)),
                    keep(facade.wait(q, 20)),
                ),
                h=facade.dispatch(cooperative(), w),
                q=facade.dispatch(ok_body(), w),
            ),
            w=facade.launch(),
        )
    )
    carrier, run, queued = seen
    assert (carrier.state, carrier.cause) == ("ended", "crashed")
    assert (run.state, run.exit) == ("ended", "lost")
    assert isinstance(run.error, CarrierGone)
    assert (queued.state, queued.exit) == ("ended", "revoked")


async def test_a_run_with_no_carrier_gets_one_of_the_pools_own_that_stops_when_idle():
    seen, keep = keeper()
    await arun(
        nu.let(
            lambda h: nu.Sequential(
                keep(facade.at),
                keep(facade.wait(h, 20)),
                nu.Delay(1.0),
                keep(nu.Collect(facade.carriers())),
            ),
            h=facade.dispatch(ok_body()),
        )
    )
    pool, run, live = seen
    assert run.exit == "ok"
    carrier = pool.status(carrier_of(run.handle))
    assert (carrier.state, carrier.cause) == ("ended", "stopped")
    assert live == []


async def test_limit_counts_only_the_actors_the_pool_places(tmp_path):
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        nu.let(
            lambda w: nu.let(
                lambda a, b: nu.Sequential(
                    nu.Delay(0.5),
                    keep(facade.status(b)),
                    facade.interrupt(a),
                    keep(facade.wait(a, 30)),
                    keep(facade.wait(b, 30)),
                    keep(facade.status(w)),
                ),
                a=facade.dispatch(cooperative()),
                b=facade.dispatch(Mark(str(ran), "b")),
            ),
            w=facade.launch(),
        ),
        limit=1,
    )
    waiting, a_end, b_end, held = seen
    assert waiting.state == "pending", waiting  # behind the placed run, not the held actor
    assert a_end.exit == "interrupted", a_end
    assert b_end.exit == "ok", b_end
    assert ran.read_text() == "b"
    assert held.state == "running"


async def test_ctx_is_entered_on_the_actor_and_a_failing_one_is_init_failed():
    seen, keep = keeper()
    ctx = nu.Provide(Marker, kwargs={"label": "up"})
    await arun(
        nu.let(
            lambda w: keep(facade.teleport(nu.FabricRef(Marker).exists(), w)), w=facade.launch()
        ),
        ctx=ctx,
    )
    assert seen == [True]
    with pytest.raises(CarrierGone) as caught:
        await arun(facade.launch(), ctx=nu.Provide(Marker, kwargs={"bogus": 1}))
    assert caught.value.cause == "init_failed"


async def test_a_stopped_carrier_reads_stopped_and_its_run_stopped():
    seen, keep = keeper()
    await arun(
        on_carrier(
            cooperative(),
            lambda w, h: nu.Sequential(
                nu.Delay(0.3),
                keep(facade.stop(w, 3.0)),
                keep(facade.status(h)),
                keep(nu.Collect(facade.carriers())),
            ),
        )
    )
    carrier, run, live = seen
    assert (carrier.state, carrier.cause) == ("ended", "stopped")
    assert (run.state, run.exit) == ("ended", "stopped")
    assert live == []


# --- by handle ---------------------------------------------------------------------


async def test_probe_and_reap_by_handle_in_this_driver():
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def by_handle(handle: object) -> object:
        before = ActorPool.probe(handle)  # type: ignore[arg-type]
        ActorPool.reap(handle)  # type: ignore[arg-type]
        return before

    await arun(
        nu.let(
            lambda w: nu.Sequential(keep(by_handle(w)), keep(facade.wait(w, 20))),
            w=facade.launch(),
        )
    )
    before, after = seen
    assert before.state == "running"
    assert (after.state, after.cause) == ("ended", "crashed")
    assert ActorPool.probe(after.handle).state == "ended"


_DRIVER = textwrap.dedent(
    """
    import json, sys, time
    import ray
    import nu
    from nustd.pool.pools import cluster
    ray.init(address=sys.argv[1], logging_level="WARNING", log_to_driver=False)
    facade = cluster.Pool()

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def say(handle):
        print(json.dumps(handle), flush=True)
        time.sleep(3600)  # never returns; the parent kills this process

    import asyncio
    asyncio.run(nu.arun(cluster.pool(name="orphan", detached=sys.argv[2] == "1",
        body=nu.let(lambda w: say(w), w=facade.launch()))))
    """
)


def _address() -> str:
    import ray

    return str(ray.get_runtime_context().gcs_address)


def _driver_launches(detached: bool) -> dict:
    """A separate driver launches an actor, prints its handle, then is SIGKILLed with no close."""
    if ray_mode() == "cluster":
        # A driver straight on the live cluster's GCS writes into the daemons'
        # session directory, which is not ours; test_live has these over Ray Client.
        pytest.skip("tier B drivers connect over Ray Client: see test_live")
    proc = subprocess.Popen(  # noqa: S603 - this interpreter, a fixed script
        [sys.executable, "-c", _DRIVER, _address(), "1" if detached else "0"],
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        # Ray may print its own lines first; the handle is the JSON one.
        line = ""
        while not line.startswith("{"):
            line = proc.stdout.readline()  # type: ignore[union-attr]
            if not line:
                msg = "the driver ended before printing a handle"
                raise RuntimeError(msg)
        handle = as_handle(json.loads(line))
    finally:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(30)
    return handle


async def test_owner_death_ends_a_non_detached_actor():
    handle = await asyncio.to_thread(_driver_launches, False)
    assert handle["detached"] is False
    assert await asyncio.to_thread(eventually, lambda: ActorPool.probe(handle).state == "ended", 60)


_REAP = textwrap.dedent(
    """
    import json, sys
    import nu
    from nustd.pool.pools import cluster
    handle = json.loads(sys.argv[1])
    nu.run(cluster.kill(nu.Literal(handle)))
    print(nu.run(cluster.status(nu.Literal(handle)))[0].state)
    """
)


async def test_a_detached_actor_outlives_its_driver_and_reap_ends_it_from_a_fresh_one():
    handle = await asyncio.to_thread(_driver_launches, True)
    assert handle["detached"] is True
    time.sleep(3.0)
    assert ActorPool.probe(handle).state == "running"
    done = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
        [sys.executable, "-c", _REAP, json.dumps(handle)],
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert await asyncio.to_thread(eventually, lambda: ActorPool.probe(handle).state == "ended", 30)
    assert done.stdout.strip().splitlines()[-1] in ("running", "ended")


# --- nesting -------------------------------------------------------------------------


async def test_an_actor_launched_by_an_actor_shares_its_fate(tmp_path):
    spot = tmp_path / "child"
    inner = cluster.Pool()
    nested = cluster.pool(
        name="inner",
        grace=2.0,
        body=nu.let(
            lambda c: nu.Sequential(Mark(str(spot), c), ops.until_interrupted()), c=inner.launch()
        ),
    )
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def child_handle(path: str) -> object:
        assert eventually(lambda: spot.exists() and spot.read_text().startswith("{"), 60)
        return as_handle(ast.literal_eval(spot.read_text()))

    @nu.host(base=nu.lang.ScalarQuery)
    def probe(handle: object) -> object:
        return ActorPool.probe(handle)  # type: ignore[arg-type]

    await arun(
        on_carrier(
            nested,
            lambda w, h: nu.let(
                lambda c: nu.Sequential(
                    keep(probe(c)), facade.kill(w), keep(c), keep(facade.wait(h, 20))
                ),
                c=child_handle(str(spot)),
            ),
        )
    )
    alive, child, run = seen
    assert alive.state == "running"
    assert child["pool"] == "inner"
    assert run.exit == "killed"
    assert await asyncio.to_thread(eventually, lambda: ActorPool.probe(child).state == "ended", 60)
