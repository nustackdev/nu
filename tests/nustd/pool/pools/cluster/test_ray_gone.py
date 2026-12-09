"""The cluster pool whose Ray went away under it (tier A): it never calls Ray again.

A user's ``ray.shutdown()`` (or a new ``ray.init()`` after it) under an open
pool. Any Ray call the pool made then would go through Ray's auto-init, a
bare ``ray.init()`` that joins whatever cluster it finds or starts a new
one. Each case runs in a driver of its own, with its own private Ray, so the
shared one of this session stays up. There, after Ray goes away, auto-init
is switched on (the default users have) and ``ray.init``, ``ray.kill``,
``ray.cancel`` and every actor call or creation are replaced by recorders
that raise: nothing can connect anywhere, and every call is seen.
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap

import pytest
from _support.pool_cases.case_cluster import ensure_ray


pytestmark = [pytest.mark.ray, pytest.mark.timeout(180)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


_GONE = textwrap.dedent(
    """
    import asyncio, json, sys, time
    import ray
    import nu
    from nustd.pool.pools.cluster import ActorPool

    mode = sys.argv[1]
    calls = []

    def up():
        ray.init(address="local", num_cpus=4, include_dashboard=False,
                 logging_level="WARNING", log_to_driver=False)

    def recorder(name):
        def call(*args, **kwargs):
            calls.append(name)
            raise RuntimeError(name + " called by a pool whose Ray went away")
        return call

    def ray_away():
        ray.shutdown()
        if mode == "reinit":
            up()
        ray.init = recorder("ray.init")
        ray.kill = recorder("ray.kill")
        ray.cancel = recorder("ray.cancel")
        ray.actor.ActorMethod._remote = recorder("actor call")
        ray.actor.ActorClass._remote = recorder("actor create")
        from ray._private import auto_init_hook
        auto_init_hook.enable_auto_connect = True  # what users have; ray.init records

    out = {}

    async def verb(name, coro):
        try:
            result = await asyncio.wait_for(coro, 10)
        except asyncio.TimeoutError:
            out[name] = "hang"
        except Exception as exc:
            out[name] = [type(exc).__name__, getattr(exc, "cause", None)]
        else:
            out[name] = ["ok", getattr(result, "state", None), getattr(result, "cause", None)]

    async def main():
        up()
        pool = ActorPool(name="gone", grace=2.0, num_cpus=0.01)
        await pool.asetup(None)
        w1 = await pool.alaunch()
        w2 = await pool.alaunch()
        h = await pool.adispatch(nu.Delay(60), w1)
        q = await pool.adispatch(nu.Delay(60), w1)
        flight = asyncio.ensure_future(pool.ateleport(nu.Delay(60), w2))
        await asyncio.sleep(1.0)
        ray_away()
        # No verb yet: the teleport in flight is released by itself.
        await verb("flight", flight)
        await verb("launch", pool.alaunch())
        await verb("dispatch", pool.adispatch(nu.Add(1, 1), w2))
        await verb("own", pool.ateleport(nu.Add(1, 1)))
        await verb("interrupt", pool.ainterrupt(h))
        await verb("cancel", pool.acancel(h))
        await verb("stop", pool.astop(w2))
        await verb("kill", pool.akill(w1))
        for name, handle in (("w1", w1), ("h", h), ("q", q), ("w2", w2)):
            s = pool.status(handle)
            out[name] = [s.state, getattr(s, "cause", None), getattr(s, "exit", None),
                         type(getattr(s, "error", None)).__name__]
        start = time.monotonic()
        await verb("close", pool.acleanup())
        out["close_s"] = round(time.monotonic() - start, 2)
        out["calls"] = calls
        print("RESULT " + json.dumps(out), flush=True)

    asyncio.run(main())
    """
)


def _away(mode: str) -> dict:
    done = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
        [sys.executable, "-c", _GONE, mode], capture_output=True, text=True, timeout=150
    )
    for line in done.stdout.splitlines():
        if line.startswith("RESULT "):
            return json.loads(line[len("RESULT ") :])
    msg = f"the driver printed no result (rc {done.returncode}):\n{done.stdout}\n{done.stderr}"
    raise AssertionError(msg)


@pytest.mark.parametrize("mode", ["shutdown", "reinit"])
def test_a_pool_whose_ray_went_away_never_calls_ray_and_ends_its_records(mode):
    out = _away(mode)
    assert out["calls"] == [], out
    # The teleport in flight is released with its carrier's loss, no verb needed.
    assert out["flight"] == ["CarrierGone", "crashed"], out
    assert out["launch"] == ["CarrierGone", "init_failed"], out
    assert out["dispatch"] == ["CarrierGone", "crashed"], out
    assert out["own"] == ["CarrierGone", "init_failed"], out
    assert out["interrupt"] == out["cancel"] == ["ok", None, None], out
    assert out["stop"] == ["ok", "ended", "crashed"], out
    assert out["kill"] == ["ok", None, None], out
    assert out["w1"][:2] == out["w2"][:2] == ["ended", "crashed"], out
    assert out["h"] == ["ended", None, "lost", "CarrierGone"], out
    assert out["q"][:3] == ["ended", None, "revoked"], out
    assert out["close"] == ["ok", None, None], out
    assert out["close_s"] < 1.0, out
