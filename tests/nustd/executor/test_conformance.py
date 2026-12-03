"""The shared conformance suite: every executor, one protocol.

Parametrized over the cases ``_support.executor_cases`` discovers (one
``case_<kind>.py`` per executor; that file is the only thing an executor adds
to join). Every test reads ``CASE.facade.capabilities`` and either asserts
the behaviour or asserts that the verb raises ``Unsupported``, so a gated
test is never silently skipped.

Each test builds one tree under the case's preset and records what it reads
with ``keep`` (a host action appending to a list), then asserts on the
records after the tree ran. Executors with workers (cap ``workers``) get one
launched worker for the test's tasks; the others dispatch with no worker.
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from typing import TYPE_CHECKING

import pytest
from _support.executor_bodies import (
    AGuarded,
    Mark,
    Marker,
    Spin,
    cooperative,
    fail_body,
    ok_body,
    polling,
    stubborn,
)
from _support.executor_cases import cases

import nu
from nustd import executor
from nustd.executor import EXITS, UnknownHandle, Unsupported, has, ops


if TYPE_CHECKING:
    from collections.abc import Callable

    from _support.executor_cases import ExecutorCase


pytestmark = pytest.mark.timeout(120)


def _params() -> list:
    return [pytest.param(case, id=case.kind, marks=case.marks) for case in cases()]


@pytest.fixture(params=_params())
def case(request: pytest.FixtureRequest) -> ExecutorCase:
    found: ExecutorCase = request.param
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
def forge(handle: object) -> object:
    """The same handle with an id nobody issued."""
    return {**handle, "id": f"{handle['id']}9999", "job": 9999}  # type: ignore[index]


def within(case: ExecutorCase, build: Callable[[object], nu.Nu]) -> nu.Nu:
    """The case's preset around ``build(worker)``: a launched worker when it has workers, else None."""
    ex = case.facade()
    if has(case.facade.fabric, "workers"):
        return case.provide(nu.let(build, w=ex.launch()))
    return case.provide(build(None))


async def arun(case: ExecutorCase, build: Callable[[object], nu.Nu]) -> None:
    await nu.arun(within(case, build))


def _ended(status: object, exit: str) -> None:
    assert status.state == "ended", status  # type: ignore[attr-defined]
    assert status.exit == exit, status  # type: ignore[attr-defined]


# --- dispatch ------------------------------------------------------------------


@pytest.mark.slow
async def test_dispatch_handles_are_json_safe_typed_and_unique(case):
    ex = case.facade()
    seen, keep = keeper()
    await arun(
        case, lambda w: nu.Sequential(*[keep(ex.dispatch(ok_body(), w)) for _ in range(100)])
    )
    assert len(seen) == 100
    for handle in seen:
        assert json.loads(json.dumps(handle)) == handle
        assert (handle["kind"], handle["level"]) == (case.kind, "task")
        assert all(isinstance(v, (str, int, float, bool)) for v in handle.values())
    assert len({h["id"] for h in seen}) == 100


async def test_ok_and_failed_exits_never_raise_and_spare_siblings(case):
    ex = case.facade()
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda a, b, c: nu.Sequential(
                keep(ex.wait(a, 20)), keep(ex.wait(b, 20)), keep(ex.status(c))
            ),
            a=ex.dispatch(ok_body(), w),
            b=ex.dispatch(fail_body(), w),
            c=ex.dispatch(cooperative(), w),
        ),
    )
    ok, failed, sibling = seen
    _ended(ok, "ok")
    assert ok.error is None
    _ended(failed, "failed")
    assert isinstance(failed.error, ZeroDivisionError)
    assert sibling.alive


async def test_status_is_readable_after_the_end(case):
    ex = case.facade()
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(keep(ex.wait(h, 20)), keep(ex.status(h))),
            h=ex.dispatch(ok_body(), w),
        ),
    )
    waited, read = seen
    _ended(read, "ok")
    assert read.handle == waited.handle
    assert read.ended_at is not None and read.started_at is not None


async def test_a_forged_handle_of_the_same_kind_is_unknown(case):
    ex = case.facade()
    with pytest.raises(UnknownHandle):
        await arun(
            case,
            lambda w: nu.let(lambda h: ex.status(forge(h)), h=ex.dispatch(ok_body(), w)),
        )


async def test_args_ship_and_no_caller_context_crosses(case, tmp_path):
    ex = case.facade()
    arg, ctx = tmp_path / "arg", tmp_path / "ctx"
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda a, b: nu.Sequential(keep(ex.wait(a, 20)), keep(ex.wait(b, 20))),
            a=ex.dispatch(lambda x: Mark(str(arg), x), w, x=nu.Add(40, 2)),
            b=nu.Provide(
                Marker,
                kwargs={"label": "caller"},
                body=ex.dispatch(Mark(str(ctx), nu.FabricRef(Marker).exists()), w),
            ),
        ),
    )
    for status in seen:
        _ended(status, "ok")
    assert arg.read_text() == "42"
    assert ctx.read_text() == "False"


# --- revoke ---------------------------------------------------------------------


async def test_revoke_a_running_task_is_false(case):
    ex = case.facade()
    if not has(case.facade.fabric, "revoke"):
        with pytest.raises(Unsupported):
            ex.revoke(nu.Literal({}))
        return
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(
                nu.Delay(0.3), keep(ex.revoke(h)), ex.interrupt(h), keep(ex.wait(h, 20))
            ),
            h=ex.dispatch(cooperative(), w),
        ),
    )
    revoked, status = seen
    assert revoked is False
    _ended(status, "interrupted")


async def test_revoke_a_pending_task_drops_it(case, tmp_path):
    ex = case.facade()
    if case.pending is None:
        assert has(case.facade.fabric, "workers"), "only mp and cluster have no visible pending"
        return
    ran = tmp_path / "ran"
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(keep(ex.status(h)), keep(ex.revoke(h)), keep(ex.wait(h, 5))),
            h=case.pending(ex, Mark(str(ran), "ran")),
        ),
    )
    before, revoked, after = seen
    assert before.state == "pending"
    assert revoked is True
    _ended(after, "revoked")
    assert after.started_at is None
    assert not ran.exists()


# --- interrupt ------------------------------------------------------------------


@pytest.mark.parametrize("body", [cooperative, polling], ids=["until_interrupted", "polling"])
async def test_interrupt_ends_a_cooperative_body(case, body):
    ex = case.facade()
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), ex.interrupt(h), keep(ex.wait(h, 20))),
            h=ex.dispatch(body(), w),
        ),
    )
    (status,) = seen
    _ended(status, "interrupted")
    assert status.interrupted_at is not None


async def test_until_interrupted_ends_a_race(case):
    ex = case.facade()
    seen, keep = keeper()
    raced = nu.Race(ops.until_interrupted(), stubborn())
    if not case.async_bodies:
        with pytest.raises(Exception):  # noqa: B017 - the executor's refusal, whatever its type
            await arun(case, lambda w: ex.dispatch(raced, w))
        return
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), ex.interrupt(h), keep(ex.wait(h, 20))),
            h=ex.dispatch(raced, w),
        ),
    )
    _ended(seen[0], "interrupted")


async def test_interrupt_on_an_ended_task_changes_nothing(case):
    ex = case.facade()
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(keep(ex.wait(h, 20)), ex.interrupt(h), keep(ex.status(h))),
            h=ex.dispatch(ok_body(), w),
        ),
    )
    _ended(seen[1], "ok")
    assert seen[1].interrupted_at is None


# --- cancel, stop, kill -------------------------------------------------------------


async def test_cancel_raises_into_an_awaiting_body(case, tmp_path):
    ex = case.facade()
    if not has(case.facade.fabric, "cancel"):
        with pytest.raises(Unsupported):
            ex.cancel(nu.Literal({}))
        return
    fin = tmp_path / "finally"
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), ex.cancel(h), keep(ex.wait(h, 20))),
            h=ex.dispatch(AGuarded(str(fin), 60), w),
        ),
    )
    _ended(seen[0], "cancelled")
    assert fin.read_text() == "finally ran"


@pytest.mark.parametrize(
    ("body", "grace"), [(cooperative, 2.0), (stubborn, 1.0)], ids=["cooperative", "stubborn"]
)
async def test_stop_ends_a_task_within_grace(case, body, grace):
    ex = case.facade()
    if not has(case.facade.fabric, "stop"):
        with pytest.raises(Unsupported):
            ex.stop(nu.Literal({}))
        return
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), keep(ex.stop(h, grace))),
            h=ex.dispatch(body(), w),
        ),
    )
    _ended(seen[0], "stopped")


async def test_kill_ends_a_body_stuck_in_sync_code(case):
    ex = case.facade()
    if not has(case.facade.fabric, "kill"):
        with pytest.raises(Unsupported):
            ex.kill(nu.Literal({}))
        return
    seen, keep = keeper()
    await arun(
        case,
        lambda w: nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), ex.kill(h), keep(ex.wait(h, 10))),
            h=ex.dispatch(Spin(60), w),
        ),
    )
    _ended(seen[0], "killed")


# --- missing verbs ----------------------------------------------------------------


_VERBS: dict[str, Callable] = {
    "launch": lambda ref, h: executor.Launch(ref),
    "workers": lambda ref, h: nu.Collect(executor.Workers(ref)),
    "teleport": lambda ref, h: executor.Teleport(ref, nu.Add(1, 1), h),
    "revoke": lambda ref, h: executor.Revoke(ref, h),
    "interrupt": lambda ref, h: executor.Interrupt(ref, h),
    "cancel": lambda ref, h: executor.Cancel(ref, h),
    "stop": lambda ref, h: executor.Stop(ref, h),
    "kill": lambda ref, h: executor.Kill(ref, h),
}


@pytest.mark.parametrize("verb", sorted(_VERBS))
async def test_a_missing_verb_fails_at_build_and_at_run(case, verb):
    fabric = case.facade.fabric
    if has(fabric, verb):
        return  # asserted by the verb's own test
    ex = case.facade()
    handle = nu.Literal({"kind": case.kind, "level": "task", "id": f"{case.kind}:x:t0"})
    with pytest.raises(Unsupported):
        getattr(ex, verb)(handle) if verb not in ("launch", "workers") else getattr(ex, verb)()
    # At run, a computed executor slot: no static check, the thunk gates it.
    term = _VERBS[verb](nu.FabricRef(fabric), handle)
    with pytest.raises(Unsupported):
        await nu.arun(case.provide(term))


def test_dispatch_on_a_worker_needs_the_workers_cap(case):
    if has(case.facade.fabric, "workers"):
        return
    with pytest.raises(Unsupported):
        case.facade().dispatch(ok_body(), nu.Literal({"kind": "mp", "level": "worker", "id": "x"}))


# --- close -----------------------------------------------------------------------


async def test_leaving_the_bracket_ends_every_task(case):
    ex = case.facade()
    seen, keep = keeper()

    def build(w: object) -> nu.Nu:
        steps = [keep(ex.at), keep(ex.dispatch(cooperative(), w)), keep(ex.dispatch(stubborn(), w))]
        if case.pending is not None:
            steps.append(keep(case.pending(ex, ok_body())))
        return nu.Sequential(*steps, nu.Delay(0.3))

    await arun(case, build)
    fabric, *handles = seen
    statuses = [fabric.status(h) for h in handles]
    for status in statuses:
        assert status.state == "ended", status
        assert status.exit in EXITS
        assert status.exit not in ("ok", "failed"), status
    if case.pending is not None:
        assert statuses[-1].exit == "revoked"


# --- runners --------------------------------------------------------------------


def test_the_sync_runner(case):
    ex = case.facade()
    seen, keep = keeper()
    tree = within(
        case,
        lambda w: nu.let(lambda h: keep(ex.wait(h, 20)), h=ex.dispatch(ok_body(), w)),
    )
    if "sync" not in case.runners:
        assert not has(case.facade.fabric, "sync")
        with pytest.raises(Exception):  # noqa: B017 - the runner's refusal, whatever its type
            nu.run(tree)
        return
    assert has(case.facade.fabric, "sync")
    nu.run(tree)
    _ended(seen[0], "ok")


def test_a_bare_body_is_never_interrupted():
    assert nu.run(ops.interrupted())[0] is False


# --- by handle, from another process --------------------------------------------------

_BY_HANDLE = textwrap.dedent(
    """
    import importlib, json, sys
    import nu
    ex = importlib.import_module(f"nustd.{sys.argv[2]}")
    handle = json.loads(sys.argv[1])
    before = nu.run(ex.status(nu.Literal(handle)))[0]
    nu.run(ex.kill(nu.Literal(handle)))
    print(json.dumps({"state": before.state, "level": before.level}))
    """
)


@pytest.mark.slow
async def test_status_and_kill_by_handle_from_another_process(case):
    if not has(case.facade.fabric, "reap"):
        return
    ex = case.facade()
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
        lambda w: nu.let(
            lambda h: nu.Sequential(nu.Delay(0.3), keep(outside(h)), keep(ex.wait(h, 10))),
            h=ex.dispatch(Spin(60), w),
        ),
    )
    read, status = seen
    assert read == {"state": "running", "level": "task"}
    # Ended by a kill nobody here asked for: its worker crashed, the task is lost.
    _ended(status, "lost")
