"""``nustd.pool.pools.tasks``: the asyncio task pool, past what the conformance suite covers.

The brief's edge cases: ``limit`` and pending, error isolation between
siblings, a body that swallows its cancel, ``strict``, the provide-site
Context, a body that blocks the loop, the gates, probe by handle, held
carriers (their ctx, their queue, teleport errors), and the pool nested in
an mp carrier (in its ``ctx`` and inside a teleported body).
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
from _support.pool_bodies import AGuarded, Mark, Marker, Spin, cooperative, ok_body, token

import nu
import nustd.pool as protocol
from nu.lang import ScalarQuery
from nustd.pool import CarrierGone, CarrierHandle, PoolClosed, RunHandle, UnknownHandle, Unsupported
from nustd.pool.pools import mp, tasks
from nustd.pool.pools.tasks import TaskPool, TaskPoolRef


if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from nu.lang.runtime import Runtime


pytestmark = pytest.mark.timeout(60)

POOL = tasks.Pool()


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


async def test_limit_keeps_runs_pending_and_each_revocable(tmp_path):
    seen, keep = keeper()
    marks = [tmp_path / f"m{i}" for i in range(3)]
    await nu.arun(
        tasks.pool(
            limit=1,
            body=nu.let(
                lambda a, b, c: nu.Sequential(
                    keep(POOL.status(b)),
                    keep(POOL.status(c)),
                    keep(POOL.revoke(c)),
                    keep(POOL.wait(a, 5)),
                    keep(POOL.wait(b, 5)),
                    keep(POOL.status(c)),
                ),
                a=POOL.dispatch(nu.Sequential(nu.Delay(0.1), Mark(str(marks[0]), "a"))),
                b=POOL.dispatch(Mark(str(marks[1]), "b")),
                c=POOL.dispatch(Mark(str(marks[2]), "c")),
            ),
        )
    )
    b_before, c_before, revoked, a_end, b_end, c_end = seen
    assert (b_before.state, c_before.state) == ("pending", "pending")
    assert revoked is True
    assert (a_end.exit, b_end.exit, c_end.exit) == ("ok", "ok", "revoked")
    assert b_end.started_at >= a_end.ended_at - 0.01
    assert [m.exists() for m in marks] == [True, True, False]


async def test_cancel_and_stop_on_a_pending_run_revoke_it(tmp_path):
    seen, keep = keeper()
    ran = tmp_path / "ran"
    await nu.arun(
        tasks.pool(
            limit=1,
            body=nu.let(
                lambda blocker, b, c: nu.Sequential(
                    POOL.cancel(b),
                    keep(POOL.wait(b, 5)),
                    keep(POOL.stop(c, 1.0)),
                    POOL.interrupt(blocker),
                ),
                blocker=POOL.dispatch(cooperative()),
                b=POOL.dispatch(Mark(str(ran), "b")),
                c=POOL.dispatch(Mark(str(ran), "c")),
            ),
        )
    )
    cancelled, stopped = seen
    assert (cancelled.exit, cancelled.started_at) == ("revoked", None)
    assert (stopped.exit, stopped.started_at) == ("revoked", None)
    assert not ran.exists()


# --- isolation of errors, and its limits ------------------------------------------------


async def test_an_error_in_one_run_leaves_its_siblings_running():
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            body=nu.let(
                lambda a, b: nu.Sequential(
                    keep(POOL.wait(b, 5)),
                    keep(POOL.status(a)),
                    POOL.interrupt(a),
                    keep(POOL.wait(a, 5)),
                ),
                a=POOL.dispatch(cooperative()),
                b=POOL.dispatch(nu.Sequential(nu.Delay(0.05), nu.Div(1, 0))),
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
                lambda spin, nap: nu.Sequential(keep(POOL.wait(nap, 5)), keep(POOL.wait(spin, 5))),
                spin=POOL.dispatch(Spin(0.5)),
                nap=POOL.dispatch(ok_body()),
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
                lambda h: nu.Sequential(
                    keep(POOL.at), keep(h), nu.Delay(0.1), keep(POOL.stop(h, 0.3))
                ),
                h=POOL.dispatch(Deaf(2.0)),
            ),
        )
    )
    pool, handle, after_stop = seen
    assert after_stop.state == "stopping", after_stop
    assert after_stop.alive
    closed = pool.status(handle)
    assert (closed.state, closed.exit) == ("ended", "lost")


# --- strict ---------------------------------------------------------------------------


@pytest.mark.parametrize("strict", [True, False])
async def test_strict_refuses_a_body_that_could_not_cross(tmp_path, strict):
    out = tmp_path / "out"
    body = Mark(str(out), nu.Literal(threading.Lock()))
    tree = tasks.pool(strict=strict, body=nu.let(lambda h: POOL.wait(h, 5), h=POOL.dispatch(body)))
    if strict:
        with pytest.raises(Exception, match=r"(?i)pickle|lock"):
            await nu.arun(tree)
        assert not out.exists()
    else:
        await nu.arun(tree)
        assert "lock" in out.read_text()


# --- context --------------------------------------------------------------------------


async def test_runs_see_the_provide_site_context_never_the_dispatchers(tmp_path):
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
                    body=nu.let(lambda h: POOL.wait(h, 5), h=POOL.dispatch(probe)),
                )
            ),
        )
    )
    assert out.read_text() == "site"


async def test_every_run_sees_what_its_carriers_ctx_bound(tmp_path):
    outs = [tmp_path / f"o{i}" for i in range(2)]
    _, keep = keeper()
    own = nu.Provide(Marker, kwargs={"label": "ctx"})
    await nu.arun(
        tasks.pool(
            ctx=own,
            body=nu.let(
                lambda a, b: nu.Sequential(keep(POOL.wait(a, 5)), keep(POOL.wait(b, 5))),
                a=POOL.dispatch(Mark(str(outs[0]), nu.GetAttr(nu.FabricRef(Marker), "label"))),
                b=POOL.dispatch(Mark(str(outs[1]), nu.GetAttr(nu.FabricRef(Marker), "label"))),
            ),
        )
    )
    assert [o.read_text() for o in outs] == ["ctx", "ctx"]


def _marked(label: str) -> nu.Provide:
    return nu.Provide(Marker, kwargs={"label": label})


async def test_the_knobs_and_the_ctx_are_values_read_when_the_pool_opens(tmp_path):
    out = tmp_path / "label"
    seen, keep = keeper()
    probe = Mark(str(out), nu.GetAttr(nu.FabricRef(Marker), "label"))
    await nu.arun(
        nu.let(
            lambda label, n: tasks.pool(
                name=nu.Str(label) + "-pool",
                limit=nu.Int(n) + 1,
                grace=nu.Float(n),
                # A term yielding the bracket: built from the run's values, not quoted.
                ctx=nu.Literal(factory=_marked, label=label),
                body=nu.let(
                    lambda h: nu.Sequential(keep(h), keep(POOL.wait(h, 5))), h=POOL.dispatch(probe)
                ),
            ),
            label="computed",
            n=1,
        )
    )
    assert out.read_text() == "computed"
    assert seen[0]["pool"] == "computed-pool"


async def test_a_run_does_not_see_the_pool_that_runs_it(tmp_path):
    out = tmp_path / "out"
    await nu.arun(
        tasks.pool(
            body=nu.let(
                lambda h: POOL.wait(h, 5),
                h=POOL.dispatch(Mark(str(out), nu.FabricRef(TaskPool).exists())),
            )
        )
    )
    assert out.read_text() == "False"


# --- tags -----------------------------------------------------------------------------


async def test_two_tagged_pools_are_addressed_apart():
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
        POOL.kill(handle)
    with pytest.raises(Unsupported):
        protocol.Kill(TaskPoolRef(), handle)
    with pytest.raises(Unsupported):
        await nu.arun(tasks.pool(body=protocol.Kill(nu.FabricRef(TaskPool), handle)))


def test_the_sync_runner_is_refused():
    with pytest.raises(Exception, match="async"):
        nu.run(tasks.pool(body=tasks.dispatch(ok_body())))


async def test_a_closed_pool_refuses_dispatch():
    pool = TaskPool(name="closed")
    await pool.asetup(nu.lang.runtime.Context())
    await pool.acleanup()
    with pytest.raises(PoolClosed):
        await pool.adispatch(ok_body())


async def test_run_verbs_on_the_fabric_refuse_a_carrier_handle():
    pool = TaskPool()
    await pool.asetup(nu.lang.runtime.Context())
    try:
        carrier = await pool.alaunch()
        for verb in (pool.arevoke, pool.ainterrupt, pool.acancel):
            with pytest.raises(Unsupported):
                await verb(carrier)
    finally:
        await pool.acleanup()


# --- held carriers --------------------------------------------------------------------


class Broken(nu.Fabric):
    """A ctx that fails to come up."""

    def setup(self, ctx: object) -> None:
        raise RuntimeError("boom")


BROKEN = nu.Provide(Broken)


async def test_a_ctx_that_fails_to_enter_refuses_the_launch():
    pool = TaskPool(name="broken")
    await pool.asetup(nu.lang.runtime.Context())
    try:
        with pytest.raises(CarrierGone) as info:
            await pool.alaunch(BROKEN)
        assert info.value.cause == "init_failed"
        assert pool.carriers() == []
    finally:
        await pool.acleanup()


async def test_a_placed_runs_ctx_that_fails_ends_it_lost():
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            ctx=BROKEN, body=nu.let(lambda h: keep(POOL.wait(h, 5)), h=POOL.dispatch(ok_body()))
        )
    )
    (status,) = seen
    assert status.exit == "lost"
    assert isinstance(status.error, RuntimeError)


async def test_teleport_raises_what_the_body_raised_and_the_carrier_serves_on():
    pool = TaskPool()
    await pool.asetup(nu.lang.runtime.Context())
    try:
        c = await pool.alaunch()
        with pytest.raises(ZeroDivisionError):
            await pool.ateleport(nu.Div(1, 0), c)
        assert await pool.ateleport(nu.Add(1, 1), c) == 2
        status = pool.status(c)
        assert status.state == "running"
        assert [type(e) for _, e in status.errors] == [ZeroDivisionError]
    finally:
        await pool.acleanup()


async def test_a_teleport_cancelled_by_someone_else_raises_cancelled():
    pool = TaskPool()
    await pool.asetup(nu.lang.runtime.Context())
    try:
        c = await pool.alaunch()
        waiter = asyncio.create_task(pool.ateleport(nu.Delay(30), c))
        await asyncio.sleep(0.1)
        current = pool.status(c).run
        assert current is not None
        await pool.acancel(current)
        with pytest.raises(protocol.Cancelled):
            await waiter
        assert pool.status(current).exit == "cancelled"
        assert await pool.ateleport(nu.Add(2, 2), c) == 4  # the carrier serves on
    finally:
        await pool.acleanup()


async def test_cancelling_a_teleport_cancels_its_run():
    pool = TaskPool()
    await pool.asetup(nu.lang.runtime.Context())
    try:
        c = await pool.alaunch()
        waiter = asyncio.create_task(pool.ateleport(nu.Delay(30), c))
        await asyncio.sleep(0.1)
        current = pool.status(c).run
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        status = await pool.await_exit(current, 5)
        assert status.exit == "cancelled"
    finally:
        await pool.acleanup()


async def test_limit_does_not_count_held_carriers():
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            limit=1,
            body=nu.let(
                lambda c: nu.let(lambda h: keep(POOL.wait(h, 5)), h=POOL.dispatch(ok_body())),
                c=POOL.launch(),
            ),
        )
    )
    assert seen[0].exit == "ok"


async def test_stop_a_placed_runs_carrier_stops_the_run():
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            body=nu.let(
                lambda h: nu.Sequential(
                    nu.Delay(0.1),
                    keep(nu.Collect(POOL.carriers())),
                    keep(POOL.stop(_carrier(h), 1.0)),
                    keep(POOL.status(h)),
                ),
                h=POOL.dispatch(cooperative()),
            )
        )
    )
    live, carrier, run = seen
    assert carrier.id not in [c["carrier"] for c in live]  # carriers() lists held ones only
    assert (carrier.state, carrier.cause) == ("ended", "stopped")
    assert run.exit == "stopped"


@nu.host(base=nu.lang.ScalarQuery)
def _carrier(handle: object) -> object:
    return protocol.carrier_of(handle)  # type: ignore[arg-type]


async def test_dispatch_to_a_stopped_carrier_raises_carrier_gone():
    pool = TaskPool()
    await pool.asetup(nu.lang.runtime.Context())
    try:
        c = await pool.alaunch()
        stopped = await pool.astop(c, 1.0)
        assert (stopped.state, stopped.cause) == ("ended", "stopped")
        with pytest.raises(CarrierGone):
            await pool.adispatch(ok_body(), c)
    finally:
        await pool.acleanup()


async def test_a_deaf_run_on_a_held_carrier_is_lost_at_close_and_the_ctx_comes_down(tmp_path):
    log = tmp_path / "ctx.log"
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            grace=0.5,
            ctx=token("held", log),
            body=nu.let(
                lambda c: nu.Sequential(
                    keep(POOL.at), keep(c), keep(POOL.dispatch(Deaf(3.0), c)), nu.Delay(0.1)
                ),
                c=POOL.launch(),
            ),
        )
    )
    pool, c, h = seen
    assert pool.status(h).exit == "lost"
    assert pool.status(c).state == "ended"
    lines = log.read_text().splitlines()
    assert [line.split()[0] for line in lines] == ["up", "down"]


# --- by handle ------------------------------------------------------------------------


def _dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])  # noqa: S603
    proc.wait()
    return proc.pid


def test_probe_reads_lost_when_the_owner_process_is_gone():
    pool = TaskPool()
    handle = RunHandle({**pool.ids.run(pool.ids.carrier("tasks")), "owner_pid": _dead_pid()})
    status = TaskPool.probe(handle)
    assert (status.state, status.exit) == ("ended", "lost")


def test_probe_reads_a_carrier_parent_died_when_the_owner_process_is_gone():
    pool = TaskPool()
    handle = CarrierHandle({**pool.ids.carrier("tasks"), "owner_pid": _dead_pid()})
    status = TaskPool.probe(handle)
    assert (status.state, status.cause) == ("ended", "parent_died")


def test_probe_refuses_a_run_its_live_owner_holds():
    pool = TaskPool()
    handle = pool.ids.run(pool.ids.carrier("tasks"))
    assert handle["owner_pid"] == os.getpid()
    with pytest.raises(UnknownHandle):
        TaskPool.probe(handle)


async def test_status_by_handle_through_the_module_op():
    seen, keep = keeper()
    await nu.arun(
        tasks.pool(
            body=nu.let(
                lambda h: nu.Sequential(keep(POOL.wait(h, 5)), keep(tasks.status(h))),
                h=POOL.dispatch(ok_body()),
            )
        )
    )
    assert seen[1].exit == "ok"


def test_handles_are_json_safe():
    pool = TaskPool(name="j")

    async def go() -> dict:
        await pool.asetup(nu.lang.runtime.Context())
        try:
            return await pool.adispatch(ok_body())
        finally:
            await pool.acleanup()

    handle = asyncio.run(go())
    assert json.loads(json.dumps(handle)) == handle
    assert handle["run"].startswith(f"tasks:{pool.ids.owner}:r")
    assert handle["pool"] == "j"


# --- nested in an mp carrier ---------------------------------------------------------------


def _eventually(path: Path, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return True
        time.sleep(0.05)
    return path.exists()


@pytest.mark.slow
async def test_a_tasks_pool_in_an_mp_carriers_ctx_serves_every_run_and_closes_with_it(tmp_path):
    ran, fin = tmp_path / "ran", tmp_path / "finally"
    seen, keep = keeper()
    resident = tasks.dispatch(AGuarded(str(fin), 60))
    quick = nu.let(lambda h: tasks.wait(h, 5), h=tasks.dispatch(Mark(str(ran), "ran")))
    await nu.arun(
        mp.pool(
            name="nest-ctx",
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
    quick_status, handle, carrier = seen
    assert quick_status.exit == "ok"
    assert ran.read_text() == "ran"
    assert (handle["kind"], handle["pool"]) == ("tasks", "inner")
    assert carrier.cause == "stopped"
    assert _eventually(fin), "the carrier's close did not end its runs"


@pytest.mark.slow
async def test_cancelling_the_outer_teleport_closes_a_tasks_pool_in_the_body(tmp_path):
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


async def test_a_teleport_keeps_its_value_when_history_drops_its_run():
    """More runs end than the history keeps while a teleport waits: it still yields its own value."""
    pool = TaskPool(name="kept")
    await pool.asetup(nu.lang.runtime.Context())
    pool._book._kept = pool._carriers._kept = 2
    try:
        out = await asyncio.gather(*(pool.ateleport(nu.Add(i, 1)) for i in range(20)))
        assert out == list(range(1, 21))
        assert len(pool._book._ended) == 2  # the history bound still holds
    finally:
        await pool.acleanup()
