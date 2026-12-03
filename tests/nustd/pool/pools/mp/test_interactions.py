"""Tree-level tests for the ``nustd.pool.pools.mp`` atoms. Real processes, no mocks.

Two drive styles are used on purpose:

- ``Provide(ProcessPool, ...)`` around the tree, for the bracket wiring.
- a ``ProcessPool`` the test builds and binds on the Context itself, for the
  cases that need to assert on the pool *after* the tree finished. A
  ``Provide`` tears its fabric down on the way out, so there would be nothing
  left to look at.
"""

from __future__ import annotations

import os
import time

import pytest
from _support.pool_carriers import RESIDENT

import nu
from nustd.pool import Carriers, Dispatch, Kill, Launch, Status, Teleport
from nustd.pool.pools import mp
from nustd.pool.pools.mp import CarrierStatus, ProcessPool, ProcessPoolRef
from nustd.pool.pools.mp import pool as pool_preset


MP = ProcessPoolRef()


pytestmark = pytest.mark.slow


class Local(nu.Shape):
    """The carrier a tree launched, held for the rest of the tree."""

    w = nu.mem.IntRef.slot()


W = Local.w


@pytest.fixture
def pool():
    p = ProcessPool(name="nu-test-tree")
    p.setup(None)
    try:
        yield p
    finally:
        p.cleanup()


@pytest.fixture
def ctx(pool):
    return nu.Context().bind(ProcessPool, pool)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def _await_true(fn, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if fn():
            return True
        time.sleep(0.01)
    return False


# --- the bracket ------------------------------------------------------------


def test_provide_launch_teleport_round_trip():
    tree = nu.Provide(
        ProcessPool,
        kwargs={"name": "nu-test-provide"},
        body=nu.mem.let(Local, Teleport(MP, nu.Add(41, 1), W), w=Launch(MP)),
    )
    value, _ = nu.run(tree)
    assert value == 42


async def test_provide_launch_teleport_round_trip_async():
    tree = nu.Provide(
        ProcessPool,
        kwargs={"name": "nu-test-provide-a"},
        body=nu.mem.let(Local, Teleport(MP, nu.Add(41, 1), W), w=Launch(MP)),
    )
    value, _ = await nu.arun(tree)
    assert value == 42


def test_provide_teardown_kills_the_carrier_it_launched():
    seen: list[int] = []

    class _Spy(ProcessPool, nu.Fabric):
        def launch(self, ctx=None):
            num = super().launch(ctx)
            seen.append(self._carriers[num["num"]].proc.pid)
            return num

    tree = nu.Provide(
        _Spy,
        kwargs={"name": "nu-test-teardown-tree"},
        body=nu.mem.let(Local, Teleport(MP, nu.Add(1, 1), W), w=Launch(MP)),
        bind_as=ProcessPool,
    )
    value, _ = nu.run(tree)
    assert value == 2
    assert seen
    assert not _pid_alive(seen[0])


# --- the no-payload requirement ---------------------------------------------


def test_carrier_id_flows_from_a_ref(ctx, pool):
    """The id reaches Teleport through a mem slot, i.e. it is a child, not payload."""
    tree = nu.mem.let(Local, Teleport(MP, nu.Add(1, 2), W), w=Launch(MP))
    value, _ = nu.run(tree, ctx)
    assert value == 3


def test_carrier_id_flows_from_a_computed_query(ctx, pool):
    """And through a query over that ref, which a payload target could never do."""
    tree = nu.mem.let(
        Local,
        Teleport(MP, nu.Add(1, 2), nu.GetItem(nu.Dict.of(w=W), "w")),
        w=Launch(MP),
    )
    value, _ = nu.run(tree, ctx)
    assert value == 3


def test_carrier_id_flows_from_a_ref_into_dispatch_and_kill(ctx, pool):
    tree = nu.mem.let(
        Local,
        Dispatch(MP, RESIDENT, W),
        w=Launch(MP),
    )
    nu.run(tree, ctx)

    num = pool.carriers()[0]
    pid = pool.status(num).handle["pid"]
    assert pool.status(num).state == "running"

    nu.run(nu.mem.let(Local, Kill(MP, target=W), w=nu.Literal(num)), ctx)
    assert pool.carriers() == []
    assert not _pid_alive(pid)


def test_pool_can_be_addressed_by_an_explicit_ref():
    """``ProcessPoolRef()`` reads the untagged binding."""
    tree = nu.Provide(
        ProcessPool,
        kwargs={"name": "nu-test-ref"},
        body=nu.mem.let(
            Local,
            Teleport(ProcessPoolRef(), nu.Add(2, 2), W),
            w=Launch(ProcessPoolRef()),
        ),
    )
    value, _ = nu.run(tree)
    assert value == 4


# --- the facade ------------------------------------------------------------


def test_the_facade_runs_the_same_as_the_constructors():
    facade = mp.Pool()
    tree = nu.Provide(
        ProcessPool,
        kwargs={"name": "nu-test-facade"},
        body=nu.mem.let(Local, facade.teleport(nu.Add(20, 22), W), w=facade.launch()),
    )
    value, _ = nu.run(tree)
    assert value == 42


def test_the_facade_drives_a_whole_lifecycle(ctx, pool):
    facade = mp.Pool()
    nu.run(
        nu.mem.let(
            Local,
            facade.dispatch(RESIDENT, W),
            w=facade.launch(),
        ),
        ctx,
    )
    num = pool.carriers()[0]
    status = nu.run(facade.status(nu.Literal(num)), ctx)[0]
    assert (status.state, status.run is not None) == ("running", True)
    assert nu.run(nu.Collect(facade.carriers()), ctx)[0] == [num]

    nu.run(facade.kill(nu.Literal(num)), ctx)
    status = nu.run(facade.status(nu.Literal(num)), ctx)[0]
    assert (status.state, status.cause, status.exitcode) == ("ended", "killed", -9)
    assert pool.carriers() == []


# --- dispatch semantics in a tree -------------------------------------------


def test_dispatch_in_a_tree_returns_promptly(ctx, pool):
    tree = nu.mem.let(
        Local,
        Dispatch(MP, RESIDENT, W),
        w=Launch(MP),
    )
    # Launch dominates the timing; the point is that it returns at all, since
    # the dispatched body never terminates.
    start = time.monotonic()
    nu.run(tree, ctx)
    assert time.monotonic() - start < 10.0
    assert pool.status(pool.carriers()[0]).state == "running"


def test_dispatch_hands_its_args_to_the_body(ctx, pool):
    tree = nu.mem.let(
        Local,
        Dispatch(MP, lambda seed: nu.Add(seed, 1), W, seed=7),
        w=Launch(MP),
    )
    nu.run(tree, ctx)
    num = pool.carriers()[0]
    # A body reading a slot with no frame on the carrier would fail with a
    # LookupError, kept on the status; it completing clean means the value crossed.
    assert _await_true(lambda: pool.status(num).run is None)
    assert pool.status(num).errors == ()


# --- teleport args ----------------------------------------------------------


def test_teleport_args_are_evaluated_in_the_caller(ctx):
    tree = nu.mem.let(
        Local,
        nu.let(lambda seed: Teleport(MP, lambda n: nu.Add(n, 1), W, n=seed * 2), seed=3),
        w=Launch(MP),
    )
    assert nu.run(tree, ctx)[0] == 7


def test_teleport_args_cross_as_values(ctx):
    body = lambda rows, meta: nu.List.of(rows, meta)  # noqa: E731
    tree = nu.mem.let(
        Local,
        Teleport(MP, body, W, rows=nu.Literal(factory=lambda: [1, 2, 3]), meta={"k": "v"}),
        w=Launch(MP),
    )
    assert nu.run(tree, ctx)[0] == [[1, 2, 3], {"k": "v"}]


def test_a_teleported_ref_is_live_on_the_carrier(ctx):
    """The generated Shapes cross with the body; its refs and a nested binding's read on the carrier."""
    body = lambda n: nu.Collect(nu.Map(nu.Iter([1, 2]), lambda x: nu.Add(x, n)))  # noqa: E731
    tree = nu.mem.let(Local, Teleport(MP, body, W, n=40), w=Launch(MP))
    assert nu.run(tree, ctx)[0] == [41, 42]


async def test_teleport_args_async(ctx):
    tree = nu.mem.let(
        Local,
        nu.List.of(
            Teleport(MP, lambda a, b: nu.Add(a, b), W, a=40, b=2),
            Teleport(MP, nu.Add(1, 2), W),
        ),
        w=Launch(MP),
    )
    assert (await nu.arun(tree, ctx))[0] == [42, 3]


def test_teleport_args_per_item_of_a_loop(ctx):
    each = nu.Map(nu.Iter([1, 2, 3]), lambda x: Teleport(MP, lambda y: nu.Mul(y, 10), W, y=x))
    tree = nu.mem.let(Local, nu.Collect(each), w=Launch(MP))
    assert nu.run(tree, ctx)[0] == [10, 20, 30]


def test_config_is_positional_so_a_parameter_can_take_its_name(ctx):
    body = lambda pool, body, carrier: nu.Add(pool, nu.Add(body, carrier))  # noqa: E731
    tree = nu.mem.let(
        Local,
        mp.Pool().teleport(body, W, pool=1, body=2, carrier=3),
        w=Launch(MP),
    )
    assert nu.run(tree, ctx)[0] == 6


@pytest.mark.parametrize(
    ("build", "match"),
    [
        (lambda: Teleport(MP, lambda a: a, 0), "no value for"),
        (lambda: Teleport(MP, lambda a: a, 0, a=1, b=2), "name no parameter"),
        (lambda: Teleport(MP, nu.Add(1, 2), 0, a=1), "a tree body takes no values"),
        (lambda: Dispatch(MP, lambda a: a, 0, b=1), "Dispatch"),
        (lambda: mp.Pool().teleport(lambda *a: a, 0), "fixed list"),
    ],
)
def test_teleport_args_are_checked_at_build(build, match):
    with pytest.raises(TypeError, match=match):
        build()


# --- the reads --------------------------------------------------------------


def test_status_as_a_tree_query(ctx, pool):
    status, _ = nu.run(nu.mem.let(Local, Status(MP, target=W), w=Launch(MP)), ctx)
    assert isinstance(status, CarrierStatus)
    assert (status.state, status.run, status.exitcode, status.cause) == (
        "running",
        None,
        None,
        None,
    )
    assert status.handle["pid"] == status.handle.get("pgid")
    assert status.handle["title"] == f"nu:{pool.name}-{status.handle['num']}"


async def test_status_as_a_tree_query_async(ctx, pool):
    num = pool.launch()
    status, _ = await nu.arun(Status(MP, target=nu.Literal(num)), ctx)
    assert status.state == "running"


def test_status_reads_a_killed_id(ctx, pool):
    num = pool.launch()
    pool.kill(num)
    value, _ = nu.run(Status(MP, target=nu.Literal(num)), ctx)
    assert (value.state, value.cause) == ("ended", "killed")


def test_the_preset_stands_the_pool_up_and_stops_it():
    facade = mp.Pool()
    tree = pool_preset(
        name="nu-test-preset",
        grace=2.0,
        body=nu.mem.let(Local, facade.teleport(nu.Add(1, 1), W), w=facade.launch()),
    )
    assert nu.run(tree)[0] == 2


def test_carriers_streams_the_ids(ctx, pool):
    a = pool.launch()
    b = pool.launch()
    value, _ = nu.run(nu.Collect(Carriers(MP)), ctx)
    assert value == [a, b]


async def test_carriers_streams_the_ids_async(ctx, pool):
    a = pool.launch()
    value, _ = await nu.arun(nu.Collect(Carriers(MP)), ctx)
    assert value == [a]


def test_unbound_pool_raises_a_named_error():
    with pytest.raises(RuntimeError, match="no pool is bound"):
        nu.run(nu.Collect(Carriers(MP)))


# --- what crosses the pipe ---------------------------------------------------


def test_a_tree_over_a_local_shape_runs_on_a_carrier(ctx):
    class Tally(nu.Shape):
        n = nu.mem.IntRef.slot()

    body = nu.mem.let(Tally, nu.Add(Tally.n, 1), n=41)
    tree = nu.mem.let(Local, Teleport(MP, body, W), w=Launch(MP))
    assert nu.run(tree, ctx)[0] == 42


async def test_a_let_runs_on_a_carrier(ctx):
    body = nu.mem.let(lambda n: nu.Add(n, 1), n=41)
    tree = nu.mem.let(Local, Teleport(MP, body, W), w=Launch(MP))
    assert (await nu.arun(tree, ctx))[0] == 42


def test_a_ctx_holding_a_local_class_reaches_the_carrier(ctx):
    class Greeter(nu.Fabric):
        pass

    bound = nu.context.FabricRef(Greeter).exists()
    launch = Launch(MP, ctx=nu.Provide(Greeter, kwargs={}, body=nu.Noop()))
    tree = nu.mem.let(Local, Teleport(MP, bound, W), w=launch)
    assert nu.run(tree, ctx)[0] is True
