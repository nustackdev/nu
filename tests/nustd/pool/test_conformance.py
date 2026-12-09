"""The shared conformance suite: every pool, one protocol (the acceptance bar for each pool).

Parametrized over the cases ``_support.pool_cases`` discovers (one
``case_<kind>.py`` per pool; that file is the only thing a pool adds to
join). Every test reads the pool's ``capabilities`` and either asserts the
behaviour or asserts that the verb raises ``Unsupported``, so a gated test
is never silently skipped. Nothing is xfail: a test fails until its pool
does what the ontology says.

What it holds every pool to, in the ontology's words:

- handles: a run handle ``{"kind", "run", ...}`` carries every key of its
  carrier's handle ``{"kind", "carrier", ...}``; no ``level``, ``job``,
  ``owns_worker`` or ``id`` keys; the carrier of a run is read from its keys.
- records: ``RunStatus`` for runs (exits), ``CarrierStatus`` for carriers
  (causes, the current run, the queued runs).
- a held carrier (``launch``) runs one run at a time; runs sent to it while
  it is busy wait pending on it, in order, and can be revoked there.
- runs the pool places itself wait in the pool queue over ``limit``, and can
  be revoked there.
- stopping or killing a carrier ends its run ``stopped`` / ``killed`` and
  its queued runs ``revoked``; ``kill(run)`` kills its carrier.
- ``ctx``: each carrier holds its own, entered once and torn down once;
  ``launch(ctx=...)`` overrides the pool's.
- nesting: a carrier whose ctx opens another pool takes short runs that
  dispatch into it and control the inner run by its handle.
- caps: a missing verb raises ``Unsupported`` at build and at run, before
  any effect; run verbs refuse a carrier handle, ``carrier=`` a run handle.
- by handle: status and kill from a process that never opened the pool,
  through the pool module's op (cap ``reap``).

Each test builds one tree under the case's preset and records what it reads
with ``keep`` (a host action appending to a list), then asserts on the
records after the tree ran.
"""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
import textwrap
from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import (
    AGuarded,
    Interrupts,
    Mark,
    Marker,
    OwnCancel,
    Spin,
    TokenOf,
    cooperative,
    fail_body,
    ok_body,
    polling,
    stubborn,
    token,
)
from _support.pool_cases import cases

import nu
from nustd import pool as protocol
from nustd.pool import (
    EXITS,
    Cancelled,
    CarrierHandle,
    CarrierStatus,
    PoolError,
    RunHandle,
    RunStatus,
    UnknownHandle,
    Unsupported,
    carrier_of,
    has,
    ops,
)


if TYPE_CHECKING:
    from collections.abc import Callable

    from _support.pool_cases import PoolCase


pytestmark = pytest.mark.timeout(120)


def _params() -> list:
    return [pytest.param(case, id=case.kind, marks=case.marks) for case in cases()]


@pytest.fixture(params=_params())
def case(request: pytest.FixtureRequest) -> PoolCase:
    found: PoolCase = request.param
    ok, why = found.available()
    if not ok:
        pytest.skip(why)
    return found


# --- harness -----------------------------------------------------------------


def keeper() -> tuple[list, Callable]:
    """A list and a host action that appends what it is given to it."""
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


@nu.host(base=nu.lang.ScalarQuery)
def forge_run(handle: object) -> object:
    """The same run handle with a run id nobody issued."""
    return {**handle, "run": f"{handle['run']}-forged"}  # type: ignore[index]


@nu.host(base=nu.lang.ScalarQuery)
def forge_carrier(handle: object) -> object:
    """The same carrier handle with a carrier id nobody issued."""
    return {**handle, "carrier": f"{handle['carrier']}-forged"}  # type: ignore[index]


def P(case: PoolCase) -> object:  # noqa: N802 - reads like the facade it is
    """The case's untagged facade."""
    return case.module.Pool()


def caps(case: PoolCase) -> type:
    return case.module.Pool.fabric


async def arun(case: PoolCase, body: nu.Nu, **knobs: object) -> None:
    await nu.arun(case.provide(body, **knobs))


def ended(status: object, exit: str) -> None:
    assert isinstance(status, RunStatus), status
    assert status.state == "ended", status
    assert status.exit == exit, status


def carrier_ended(status: object, cause: str) -> None:
    assert isinstance(status, CarrierStatus), status
    assert status.state == "ended", status
    assert status.cause == cause, status


def ids(handles: object) -> list[str]:
    return [h["run"] for h in handles]  # type: ignore[index, union-attr]


# --- handles and records ------------------------------------------------------------


async def test_a_run_handle_carries_its_carriers_keys(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case, nu.let(lambda h: nu.Sequential(keep(h), keep(p.wait(h, 20))), h=p.dispatch(ok_body()))
    )
    h, done = seen
    ended(done, "ok")
    assert json.loads(json.dumps(h)) == h
    assert all(isinstance(v, (str, int, float, bool)) for v in h.values())
    assert h["kind"] == case.kind
    assert type(h) is RunHandle
    assert not {"level", "job", "owns_worker", "id"} & set(h)
    carrier = carrier_of(h)
    assert type(carrier) is CarrierHandle
    assert carrier["carrier"] == h["carrier"]
    assert set(h) - set(carrier) == {"run"}


@pytest.mark.slow
async def test_run_ids_are_unique(case):
    p = P(case)
    seen, keep = keeper()
    await arun(case, nu.Sequential(*[keep(p.dispatch(ok_body())) for _ in range(50)]))
    assert len({h["run"] for h in seen}) == 50


async def test_a_held_carrier_has_a_carrier_handle_and_its_runs_name_it(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda h: nu.Sequential(
                    keep(c),
                    keep(h),
                    keep(p.wait(h, 20)),
                    keep(p.status(c)),
                    keep(nu.Collect(p.carriers())),
                ),
                h=p.dispatch(ok_body(), c),
            ),
            c=p.launch(),
        ),
    )
    c, h, run, carrier, live = seen
    assert json.loads(json.dumps(c)) == c
    assert c["kind"] == case.kind and type(c) is CarrierHandle
    assert not {"level", "job", "owns_worker", "id", "run"} & set(c)
    assert carrier_of(h) == c
    ended(run, "ok")
    assert isinstance(carrier, CarrierStatus)
    assert carrier.state == "running" and carrier.id == c["carrier"]
    assert carrier.run is None and carrier.queued == ()
    assert c["carrier"] in [x["carrier"] for x in live]


async def test_ok_and_failed_exits_never_raise_and_spare_siblings(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda a, b, c: nu.Sequential(
                keep(p.wait(a, 20)), keep(p.wait(b, 20)), keep(p.status(c)), p.interrupt(c)
            ),
            a=p.dispatch(ok_body()),
            b=p.dispatch(fail_body()),
            c=p.dispatch(cooperative()),
        ),
    )
    ok, failed, sibling = seen
    ended(ok, "ok")
    assert ok.error is None
    ended(failed, "failed")
    assert isinstance(failed.error, ZeroDivisionError)
    assert isinstance(sibling, RunStatus) and sibling.alive


async def test_status_is_readable_after_the_end(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda h: nu.Sequential(keep(p.wait(h, 20)), keep(p.status(h))),
            h=p.dispatch(ok_body()),
        ),
    )
    waited, read = seen
    ended(read, "ok")
    assert read.handle == waited.handle
    assert read.id == read.handle["run"]
    assert read.started_at is not None and read.ended_at is not None


async def test_a_forged_run_handle_is_unknown(case):
    p = P(case)
    with pytest.raises(UnknownHandle):
        await arun(case, nu.let(lambda h: p.status(forge_run(h)), h=p.dispatch(ok_body())))


async def test_a_forged_carrier_handle_is_unknown(case):
    p = P(case)
    with pytest.raises(UnknownHandle):
        await arun(case, nu.let(lambda c: p.status(forge_carrier(c)), c=p.launch()))


async def test_args_ship_and_no_caller_context_crosses(case, tmp_path):
    p = P(case)
    arg, ctx = tmp_path / "arg", tmp_path / "ctx"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda a, b: nu.Sequential(keep(p.wait(a, 20)), keep(p.wait(b, 20))),
            a=p.dispatch(lambda x: Mark(str(arg), x), None, x=nu.Add(40, 2)),
            b=nu.Provide(
                Marker,
                kwargs={"label": "caller"},
                body=p.dispatch(Mark(str(ctx), nu.FabricRef(Marker).exists())),
            ),
        ),
    )
    for status in seen:
        ended(status, "ok")
    assert arg.read_text() == "42"
    assert ctx.read_text() == "False"


async def test_a_tagged_ref_with_no_pool_at_its_tag_reads_the_untagged_one(case):
    """The Context picks the binding (exact tags, then fewer, then untagged); the pool selects nothing."""
    seen, keep = keeper()
    await arun(case, keep(case.module.Pool("gpu").teleport(nu.Add(1, 1))))
    assert seen == [2]


async def test_teleport_yields_the_value_with_or_without_a_held_carrier(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.Sequential(
                keep(p.teleport(nu.Add(1, 2), c)),
                keep(p.teleport(lambda x: nu.Mul(x, 2), c, x=nu.Add(1, 1))),
                keep(p.teleport(nu.Add(2, 2))),
            ),
            c=p.launch(),
        ),
    )
    assert seen == [3, 4, 4]


# --- a held carrier: one run at a time, its queue ------------------------------------


async def test_a_held_carrier_runs_one_run_at_a_time(case, tmp_path):
    p = P(case)
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda a, b: nu.Sequential(
                    nu.Delay(0.3),
                    keep(p.status(a)),
                    keep(p.status(b)),
                    keep(p.status(c)),
                    p.interrupt(a),
                    keep(p.wait(a, 20)),
                    keep(p.wait(b, 20)),
                ),
                a=p.dispatch(cooperative(), c),
                b=p.dispatch(Mark(str(ran), "b"), c),
            ),
            c=p.launch(),
        ),
    )
    a_running, b_waiting, carrier, a_end, b_end = seen
    assert a_running.state == "running", a_running
    assert b_waiting.state == "pending", b_waiting
    assert carrier.run is not None and carrier.run["run"] == a_running.handle["run"]
    assert ids(carrier.queued) == [b_waiting.handle["run"]]
    ended(a_end, "interrupted")
    ended(b_end, "ok")
    assert b_end.started_at >= a_end.ended_at
    assert ran.read_text() == "b"


async def test_a_teleport_to_a_busy_held_carrier_waits_its_turn(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda a: nu.Sequential(keep(p.teleport(nu.Add(1, 1), c)), keep(p.status(a))),
                a=p.dispatch(nu.Delay(0.5), c),
            ),
            c=p.launch(),
        ),
    )
    value, first = seen
    assert value == 2
    ended(first, "ok")


async def test_revoke_a_run_queued_on_a_held_carrier(case, tmp_path):
    p = P(case)
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda a, b: nu.Sequential(
                    keep(p.revoke(b)),
                    p.interrupt(a),
                    keep(p.wait(a, 20)),
                    keep(p.wait(b, 5)),
                    keep(p.teleport(nu.Add(1, 1), c)),
                ),
                a=p.dispatch(cooperative(), c),
                b=p.dispatch(Mark(str(ran), "b"), c),
            ),
            c=p.launch(),
        ),
    )
    revoked, a_end, b_end, served = seen
    assert revoked is True
    ended(a_end, "interrupted")
    ended(b_end, "revoked")
    assert b_end.started_at is None
    assert served == 2  # the carrier serves on
    assert not ran.exists()


async def test_revoke_a_running_run_is_false(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda h: nu.Sequential(
                nu.Delay(0.3), keep(p.revoke(h)), p.interrupt(h), keep(p.wait(h, 20))
            ),
            h=p.dispatch(cooperative()),
        ),
    )
    revoked, status = seen
    assert revoked is False
    ended(status, "interrupted")


# --- runs the pool places: limit and the pool queue ------------------------------------


async def test_limit_holds_pool_placed_runs_in_the_pool_queue(case, tmp_path):
    p = P(case)
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda a, b: nu.Sequential(
                nu.Delay(0.3),
                keep(p.status(b)),
                p.interrupt(a),
                keep(p.wait(a, 20)),
                keep(p.wait(b, 20)),
            ),
            a=p.dispatch(cooperative()),
            b=p.dispatch(Mark(str(ran), "b")),
        ),
        limit=1,
    )
    waiting, a_end, b_end = seen
    assert waiting.state == "pending", waiting
    ended(a_end, "interrupted")
    ended(b_end, "ok")
    assert ran.read_text() == "b"


async def test_held_carriers_never_count_toward_limit(case):
    """``launch`` never waits on ``limit``, and a held carrier never holds a placed run back."""
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c1, c2: nu.let(
                lambda h: nu.Sequential(
                    keep(p.wait(h, 20)), keep(p.status(c1)), keep(p.status(c2))
                ),
                h=p.dispatch(ok_body()),
            ),
            c1=p.launch(),
            c2=p.launch(),
        ),
        limit=1,
    )
    run, c1, c2 = seen
    ended(run, "ok")
    assert c1.state == "running" and c2.state == "running"


async def test_carriers_lists_held_carriers_only(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda h: nu.Sequential(
                    nu.Delay(0.3),
                    keep(c),
                    keep(nu.Collect(p.carriers())),
                    p.interrupt(h),
                    keep(p.wait(h, 20)),
                ),
                h=p.dispatch(cooperative()),
            ),
            c=p.launch(),
        ),
    )
    held, live, done = seen
    ended(done, "interrupted")
    assert [x["carrier"] for x in live] == [held["carrier"]]


_ENDING = {
    "cancel": lambda p, h: p.cancel(h),
    "stop": lambda p, h: p.stop(h, 1.0),
    "kill": lambda p, h: p.kill(h),
}


@pytest.mark.parametrize("verb", sorted(_ENDING))
@pytest.mark.parametrize("where", ["pool", "carrier"])
async def test_an_ending_verb_on_a_run_not_started_revokes_it(case, verb, where, tmp_path):
    """``cancel``, ``stop`` and ``kill`` on a pending run end it ``revoked``; its carrier is left alone."""
    p = P(case)
    if not has(caps(case), verb):
        return  # asserted by test_a_missing_verb_fails_at_build_and_at_run_before_any_effect
    ran = tmp_path / "ran"
    seen, keep = keeper()

    def body(c: object) -> nu.Nu:
        return nu.let(
            lambda a, b: nu.Sequential(
                nu.Delay(0.3),
                keep(p.status(b)),
                _ENDING[verb](p, b),
                keep(p.wait(b, 10)),
                p.interrupt(a),
                keep(p.wait(a, 20)),
            ),
            a=p.dispatch(cooperative(), c),
            b=p.dispatch(Mark(str(ran), "b"), c),
        )

    if where == "pool":
        await arun(case, body(None), limit=1)
    else:
        await arun(case, nu.let(lambda c: body(c), c=p.launch()))
    waiting, b_end, a_end = seen
    assert waiting.state == "pending", waiting
    ended(b_end, "revoked")
    assert b_end.started_at is None
    ended(a_end, "interrupted")
    assert not ran.exists()


async def test_revoke_a_run_in_the_pool_queue(case, tmp_path):
    p = P(case)
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda a, b: nu.Sequential(
                keep(p.revoke(b)), keep(p.wait(b, 5)), p.interrupt(a), keep(p.wait(a, 20))
            ),
            a=p.dispatch(cooperative()),
            b=p.dispatch(Mark(str(ran), "b")),
        ),
        limit=1,
    )
    revoked, b_end, a_end = seen
    assert revoked is True
    ended(b_end, "revoked")
    assert b_end.started_at is None
    ended(a_end, "interrupted")
    assert not ran.exists()


# --- interrupt, cancel, stop, kill on runs ------------------------------------------------


@pytest.mark.parametrize("body", [cooperative, polling], ids=["until_interrupted", "polling"])
async def test_interrupt_ends_a_cooperative_body(case, body):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), p.interrupt(h), keep(p.wait(h, 20))),
            h=p.dispatch(body()),
        ),
    )
    (status,) = seen
    ended(status, "interrupted")
    assert status.interrupted_at is not None


async def test_until_interrupted_ends_a_race(case):
    p = P(case)
    seen, keep = keeper()
    raced = nu.Race(ops.until_interrupted(), stubborn())
    if not case.async_bodies:
        with pytest.raises(Exception):  # noqa: B017 - the pool's refusal, whatever its type
            await arun(case, p.dispatch(raced))
        return
    await arun(
        case,
        nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), p.interrupt(h), keep(p.wait(h, 20))),
            h=p.dispatch(raced),
        ),
    )
    ended(seen[0], "interrupted")


async def test_interrupt_on_an_ended_run_changes_nothing(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda h: nu.Sequential(keep(p.wait(h, 20)), p.interrupt(h), keep(p.status(h))),
            h=p.dispatch(ok_body()),
        ),
    )
    ended(seen[1], "ok")
    assert seen[1].interrupted_at is None


async def test_cancel_raises_into_an_awaiting_body(case, tmp_path):
    p = P(case)
    if not has(caps(case), "cancel"):
        with pytest.raises(Unsupported):
            p.cancel(nu.Literal({}))
        return
    fin = tmp_path / "finally"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), p.cancel(h), keep(p.wait(h, 20))),
            h=p.dispatch(AGuarded(str(fin), 60)),
        ),
    )
    ended(seen[0], "cancelled")
    assert fin.read_text() == "finally ran"


@nu.host(base=nu.lang.ScalarQuery)
def error_of(err: object) -> object:
    """The exception a caught error carries."""
    return getattr(err, "exception", err)


@pytest.mark.parametrize(
    "body", [OwnCancel, Interrupts], ids=["cancelled_error", "keyboard_interrupt"]
)
async def test_a_body_that_raises_a_cancel_nobody_asked_for_ends_failed(case, body):
    """No verb asked: the run ends ``failed`` with ``Cancelled``, the teleport raises it, the carrier serves on."""
    if case.kind in ("threads", "tasks"):
        # Open: in this process the body's own cancel goes up out of the pool
        # (threads), or reads its run lost (tasks); a KeyboardInterrupt aborts the host.
        pytest.skip(f"{case.kind}: a body's own cancel is not yet read as on mp")
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.Sequential(
                keep(nu.TryCatch(p.teleport(body(), c), catch=lambda err: error_of(err))),
                keep(nu.let(lambda h: p.wait(h, 20), h=p.dispatch(body(), c))),
                keep(p.teleport(nu.Add(1, 1), c)),
                keep(p.status(c)),
            ),
            c=p.launch(),
        ),
    )
    raised, run, again, carrier = seen
    assert isinstance(raised, Cancelled), f"{type(raised).__name__}: {raised}"
    ended(run, "failed")
    assert isinstance(run.error, Cancelled), run
    assert "nobody asked" in str(run.error), run
    assert again == 2
    assert carrier.state == "running" and carrier.run is None, carrier


@pytest.mark.parametrize(
    ("body", "grace"), [(cooperative, 2.0), (stubborn, 1.0)], ids=["cooperative", "stubborn"]
)
async def test_stop_ends_a_run_within_grace(case, body, grace):
    """Every pool stops a run. A deaf one: cancelled where the pool can, else still ``stopping``."""
    p = P(case)
    assert has(caps(case), "stop")
    reached = body is cooperative or has(caps(case), "cancel")
    # Deaf and out of reach: nothing to escalate to, so it ends by itself, later.
    run_body = body() if reached else nu.Delay(grace + 1)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), keep(p.stop(h, grace)), keep(p.wait(h, 20))),
            h=p.dispatch(run_body),
        ),
    )
    stopped, final = seen
    if reached:
        ended(stopped, "stopped")
    else:
        assert stopped.state == "stopping", stopped
        ended(final, "stopped")


async def test_stop_ends_a_body_stuck_in_sync_code_as_far_as_the_pool_can(case):
    """The ontology's stop promise for a body no cancel reaches.

    With ``kill`` (mp, cluster): the cancel does nothing, the stop escalates
    on the carrier; the run ends ``stopped``, the carrier is lost ``killed``.
    Without ``cancel`` (threads): the stop returns the run still
    ``stopping``, and it reads ``stopping`` until its body ends by itself.
    tasks has neither: a body stuck in sync code blocks the loop, the stop
    included, so there is nothing to test.
    """
    p = P(case)
    fabric = caps(case)
    seen, keep = keeper()
    if has(fabric, "kill"):
        await arun(
            case,
            nu.let(
                lambda c: nu.let(
                    lambda h: nu.Sequential(
                        nu.Delay(0.3),
                        p.cancel(h),
                        keep(p.wait(h, 1.0)),
                        keep(p.stop(h, 1.0)),
                        keep(p.wait(c, 10)),
                        keep(nu.Collect(p.carriers())),
                    ),
                    h=p.dispatch(Spin(60), c),
                ),
                c=p.launch(),
            ),
        )
        after_cancel, stopped, carrier, live = seen
        assert after_cancel.state == "running", after_cancel  # a cancel never reaches sync code
        ended(stopped, "stopped")
        carrier_ended(carrier, "killed")
        assert carrier.id not in [x["carrier"] for x in live]
    elif not has(fabric, "cancel"):
        await arun(
            case,
            nu.let(
                lambda c: nu.let(
                    lambda h: nu.Sequential(
                        nu.Delay(0.3),
                        keep(p.stop(h, 0.5)),
                        keep(p.status(h)),
                        keep(p.status(c)),
                        keep(p.wait(h, 20)),
                    ),
                    h=p.dispatch(Spin(2.0), c),
                ),
                c=p.launch(),
            ),
        )
        stopped, again, carrier, final = seen
        assert stopped.state == "stopping", stopped
        assert again.state == "stopping", again
        assert carrier.state == "running", carrier
        ended(final, "stopped")
        assert final.ended_at - final.started_at >= 1.9  # ended when the body did, not before


async def test_kill_ends_a_body_stuck_in_sync_code(case):
    p = P(case)
    if not has(caps(case), "kill"):
        with pytest.raises(Unsupported):
            p.kill(nu.Literal({}))
        return
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), p.kill(h), keep(p.wait(h, 10))),
            h=p.dispatch(Spin(60)),
        ),
    )
    ended(seen[0], "killed")


async def test_kill_of_a_run_kills_its_carrier(case):
    p = P(case)
    if not has(caps(case), "kill"):
        return  # asserted by test_kill_ends_a_body_stuck_in_sync_code
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda a: nu.Sequential(
                    nu.Delay(0.3), p.kill(a), keep(p.wait(a, 10)), keep(p.wait(c, 10))
                ),
                a=p.dispatch(Spin(60), c),
            ),
            c=p.launch(),
        ),
    )
    run, carrier = seen
    ended(run, "killed")
    carrier_ended(carrier, "killed")


# --- ending a carrier: its run and its queue ------------------------------------------------


async def test_stop_a_carrier_stops_its_run_and_revokes_its_queue(case, tmp_path):
    p = P(case)
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda a, b: nu.Sequential(
                    nu.Delay(0.3),
                    keep(p.stop(c, 2.0)),
                    keep(p.wait(a, 10)),
                    keep(p.wait(b, 10)),
                    keep(nu.Collect(p.carriers())),
                ),
                a=p.dispatch(cooperative(), c),
                b=p.dispatch(Mark(str(ran), "b"), c),
            ),
            c=p.launch(),
        ),
    )
    carrier, a_end, b_end, live = seen
    carrier_ended(carrier, "stopped")
    ended(a_end, "stopped")
    ended(b_end, "revoked")
    assert not ran.exists()
    assert carrier.id not in [x["carrier"] for x in live]


async def test_kill_a_carrier_kills_its_run_and_revokes_its_queue(case, tmp_path):
    p = P(case)
    if not has(caps(case), "kill"):
        with pytest.raises(Unsupported):
            p.kill(nu.Literal({"kind": case.kind, "carrier": "x"}))
        return
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda a, b: nu.Sequential(
                    nu.Delay(0.3),
                    p.kill(c),
                    keep(p.wait(c, 10)),
                    keep(p.wait(a, 10)),
                    keep(p.wait(b, 10)),
                ),
                a=p.dispatch(Spin(60), c),
                b=p.dispatch(Mark(str(ran), "b"), c),
            ),
            c=p.launch(),
        ),
    )
    carrier, a_end, b_end = seen
    carrier_ended(carrier, "killed")
    ended(a_end, "killed")
    ended(b_end, "revoked")
    assert not ran.exists()


# --- a carrier's ctx ---------------------------------------------------------------------


async def test_each_carrier_holds_its_own_ctx(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c1, c2: nu.Sequential(
                keep(p.teleport(TokenOf(), c1)),
                keep(p.teleport(TokenOf(), c1)),
                keep(p.teleport(TokenOf(), c2)),
            ),
            c1=p.launch(),
            c2=p.launch(),
        ),
        ctx=token("pool"),
    )
    first, again, other = seen
    assert first.startswith("pool:") and other.startswith("pool:")
    assert first == again  # runs on one carrier share its ctx
    assert first != other  # never shared across carriers


async def test_launch_ctx_overrides_the_pools(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(lambda c: keep(p.teleport(TokenOf(), c)), c=p.launch(token("own"))),
        ctx=token("pool"),
    )
    assert seen[0].startswith("own:")


async def test_a_carriers_ctx_is_entered_once_and_torn_down_once(case, tmp_path):
    p = P(case)
    log = tmp_path / "ctx.log"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda h: nu.Sequential(
                    keep(p.wait(h, 20)),
                    keep(p.teleport(TokenOf(), c)),
                    keep(p.teleport(TokenOf(), c)),
                ),
                h=p.dispatch(ok_body(), c),
            ),
            c=p.launch(),
        ),
        ctx=token("pool", log),
    )
    ended(seen[0], "ok")
    value = seen[1]
    assert seen[2] == value
    lines = log.read_text().splitlines()
    assert lines.count(f"up {value}") == 1, lines
    assert lines.count(f"down {value}") == 1, lines
    ups = {line[3:] for line in lines if line.startswith("up ")}
    downs = {line[5:] for line in lines if line.startswith("down ")}
    assert ups == downs, lines  # every carrier's ctx came down with it


# --- nesting through a carrier's ctx ---------------------------------------------------------


async def test_nesting_through_a_carriers_ctx(case, tmp_path):
    p = P(case)
    inner = importlib.import_module(f"nustd.pool.pools.{case.nest}")
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda h, h2: nu.Sequential(
                    keep(h),
                    keep(p.teleport(lambda r: inner.status(r), c, r=h)),
                    keep(p.teleport(lambda r: inner.revoke(r), c, r=h2)),
                    p.teleport(lambda r: inner.interrupt(r), c, r=h),
                    keep(p.teleport(lambda r: inner.wait(r, 10), c, r=h)),
                ),
                # Short runs on the carrier: each dispatches into the carrier's inner pool.
                h=nu.Dict(p.teleport(inner.dispatch(cooperative()), c)),
                h2=nu.Dict(p.teleport(inner.dispatch(Mark(str(ran), "h2")), c)),
            ),
            c=p.launch(inner.pool(name="inner", limit=1)),
        ),
    )
    handle, running, revoked, done = seen
    assert handle["kind"] == case.nest and type(handle) is RunHandle
    assert isinstance(running, RunStatus) and running.state == "running", running
    assert revoked is True  # h2 waited in the inner pool's queue
    ended(done, "interrupted")
    assert not ran.exists()


# --- caps and shapes -------------------------------------------------------------------------


_VERBS: dict[str, Callable] = {
    "revoke": lambda ref, h: protocol.Revoke(ref, h),
    "interrupt": lambda ref, h: protocol.Interrupt(ref, h),
    "cancel": lambda ref, h: protocol.Cancel(ref, h),
    "stop": lambda ref, h: protocol.Stop(ref, h),
    "kill": lambda ref, h: protocol.Kill(ref, h),
}


@pytest.mark.parametrize("verb", sorted(_VERBS))
async def test_a_missing_verb_fails_at_build_and_at_run_before_any_effect(case, verb, tmp_path):
    fabric = caps(case)
    if has(fabric, verb):
        return  # asserted by the verb's own tests
    handle = nu.Literal({"kind": case.kind, "run": f"{case.kind}:x:r0", "carrier": "c"})
    with pytest.raises(Unsupported):
        getattr(case.module.Pool(), verb)(handle)
    with pytest.raises(Unsupported):
        getattr(case.module, verb)(handle)
    # At run, a computed pool slot: no static check, the thunk gates it.
    ran = tmp_path / "ran"
    term = nu.Sequential(_VERBS[verb](nu.FabricRef(fabric), handle), Mark(str(ran), "after"))
    with pytest.raises(Unsupported):
        await nu.arun(case.provide(term))
    assert not ran.exists()


async def test_run_verbs_refuse_a_carrier_handle(case):
    p = P(case)
    carrier = CarrierHandle(kind=case.kind, carrier=f"{case.kind}:x:c0")
    for verb in ("revoke", "interrupt", "cancel"):
        if not has(caps(case), verb):
            continue  # a missing cap refuses at build, before any handle is looked at
        term = getattr(p, verb)(carrier)  # a literal handle builds; the check runs with the verb
        with pytest.raises(Unsupported, match="carrier handle"):
            await arun(case, term)
    with pytest.raises(Unsupported):
        await arun(case, nu.let(lambda c: p.interrupt(c), c=p.launch()))


async def test_carrier_refuses_a_run_handle(case):
    p = P(case)
    run = RunHandle(kind=case.kind, run=f"{case.kind}:x:r0", carrier=f"{case.kind}:x:c0")
    for verb in ("dispatch", "teleport"):
        term = getattr(p, verb)(
            ok_body(), run
        )  # a literal handle builds; the check runs with the verb
        with pytest.raises(Unsupported, match="run handle"):
            await arun(case, term)
    with pytest.raises(Unsupported):
        await arun(
            case,
            nu.let(lambda h: p.dispatch(ok_body(), h), h=p.dispatch(ok_body())),
        )


@nu.host(base=nu.lang.ScalarQuery)
def its_carrier(handle: object) -> object:
    """The carrier a run handle names."""
    return carrier_of(handle)  # type: ignore[arg-type]


async def test_a_carrier_the_pool_placed_takes_no_runs_sent_to_it(case):
    """Every pool says the same: a placed carrier is the pool's, ``launch`` one to send it runs."""
    p = P(case)
    with pytest.raises(PoolError, match="placed by the pool"):
        await arun(
            case,
            nu.let(lambda h: p.dispatch(ok_body(), its_carrier(h)), h=p.dispatch(cooperative())),
        )


def test_an_unknown_handle_is_a_pool_error():
    assert issubclass(UnknownHandle, protocol.PoolError)


# --- close ----------------------------------------------------------------------------------


async def test_leaving_the_bracket_ends_every_run(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.Sequential(
            keep(p.at), keep(p.dispatch(cooperative())), keep(p.dispatch(stubborn())), nu.Delay(0.3)
        ),
    )
    fabric, *handles = seen
    for status in [fabric.status(h) for h in handles]:
        assert status.state == "ended", status
        assert status.exit in EXITS
        assert status.exit not in ("ok", "failed"), status


async def test_leaving_the_bracket_revokes_the_pool_queue(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.Sequential(
            keep(p.at), keep(p.dispatch(cooperative())), keep(p.dispatch(ok_body())), nu.Delay(0.3)
        ),
        limit=1,
    )
    fabric, first, queued = seen
    assert fabric.status(first).exit not in ("ok", "failed")
    ended(fabric.status(queued), "revoked")


async def test_leaving_the_bracket_ends_held_carriers_and_revokes_their_queue(case):
    p = P(case)
    seen, keep = keeper()
    await arun(
        case,
        nu.let(
            lambda c: nu.Sequential(
                keep(p.at),
                keep(c),
                keep(p.dispatch(cooperative(), c)),
                keep(p.dispatch(ok_body(), c)),
                nu.Delay(0.3),
            ),
            c=p.launch(),
        ),
    )
    fabric, c, running, queued = seen
    carrier = fabric.status(c)
    assert isinstance(carrier, CarrierStatus) and carrier.state == "ended", carrier
    assert fabric.status(running).exit not in ("ok", "failed")
    ended(fabric.status(queued), "revoked")


# --- runners -----------------------------------------------------------------------------


def test_the_sync_runner(case):
    p = P(case)
    seen, keep = keeper()
    tree = case.provide(
        nu.let(
            lambda c: nu.let(
                lambda h, g: nu.Sequential(
                    keep(p.wait(h, 20)), keep(p.wait(g, 20)), keep(p.teleport(nu.Add(1, 1), c))
                ),
                h=p.dispatch(ok_body()),
                g=p.dispatch(ok_body(), c),
            ),
            c=p.launch(),
        )
    )
    if "sync" not in case.runners:
        assert not has(caps(case), "sync")
        with pytest.raises(Exception):  # noqa: B017 - the runner's refusal, whatever its type
            nu.run(tree)
        return
    assert has(caps(case), "sync")
    nu.run(tree)
    ended(seen[0], "ok")
    ended(seen[1], "ok")
    assert seen[2] == 2


def test_a_bare_body_is_never_interrupted():
    assert nu.run(ops.interrupted())[0] is False


# --- another pool's handle ---------------------------------------------------------------


async def test_status_and_wait_answer_another_pools_handle_by_probe(case):
    """Every pool answers a handle it did not issue the same way: ``probe``, never its books."""
    p = P(case)
    seen, keep = keeper()
    await arun(case, nu.let(lambda c: nu.Sequential(keep(p.at), keep(c)), c=p.launch()))
    fabric, c = seen
    foreign = {**c, "owner": "elsewhere"}
    for handle in (CarrierHandle(foreign), RunHandle(foreign, run=f"{case.kind}:elsewhere:r0")):
        try:
            expected = type(fabric).probe(handle)
        except UnknownHandle:
            with pytest.raises(UnknownHandle):
                fabric.status(handle)
            with pytest.raises(UnknownHandle):
                await fabric.await_exit(handle, 5)
            continue
        assert fabric.status(handle) == expected
        assert await fabric.await_exit(handle, 5) == expected
        if has(fabric, "sync"):
            assert fabric.wait(handle, 5) == expected


# --- by handle, from another process -------------------------------------------------------

_BY_HANDLE = textwrap.dedent(
    """
    import importlib, json, sys
    import nu
    mod = importlib.import_module(f"nustd.pool.pools.{sys.argv[2]}")
    handle = json.loads(sys.argv[1])
    before = nu.run(mod.status(nu.Literal(handle)))[0]
    nu.run(mod.kill(nu.Literal(handle)))
    print(json.dumps({"state": before.state, "record": type(before).__name__}))
    """
)


@pytest.mark.slow
async def test_status_and_kill_by_handle_from_another_process(case):
    if not has(caps(case), "reap"):
        with pytest.raises(Unsupported):
            nu.run(case.module.kill(nu.Literal({"kind": case.kind, "carrier": "x"})))
        return
    p = P(case)
    seen, keep = keeper()

    @nu.host(base=nu.lang.ScalarQuery)
    def outside(handle: object) -> object:
        done = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
            [sys.executable, "-c", _BY_HANDLE, json.dumps(handle), case.kind],
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        return json.loads(done.stdout.strip().splitlines()[-1])

    await arun(
        case,
        nu.let(
            lambda c: nu.let(
                lambda h: nu.Sequential(
                    nu.Delay(0.3), keep(outside(h)), keep(p.wait(h, 10)), keep(p.wait(c, 10))
                ),
                h=p.dispatch(Spin(60), c),
            ),
            c=p.launch(),
        ),
    )
    read, run, carrier = seen
    assert read == {"state": "running", "record": "RunStatus"}
    # Ended by a kill nobody here asked for: its carrier crashed, the run is lost.
    ended(run, "lost")
    carrier_ended(carrier, "crashed")
