"""The cluster pool without Ray: term shapes, knobs, and how a teleport ships its args.

A stand-in pool is bound as the ``ActorPool``: its ``ateleport`` puts the term
through the wire and runs it on a Context of its own, the way the actor does,
so nothing of the caller's Context reaches the body. Runs anywhere, Ray or
not.
"""

from __future__ import annotations

import pytest

import nu
import nustd.pool as protocol
from nu.lang import wire
from nustd.pool import CarrierHandle
from nustd.pool.pools import cluster
from nustd.pool.pools.cluster import ActorPool, ActorPoolRef


C0 = CarrierHandle(kind="cluster", carrier="c0")


class _StandIn(ActorPool):
    """What a teleport needs of an ``ActorPool``: ``ateleport(term, carrier)``, run elsewhere."""

    def __init__(self) -> None:
        super().__init__()
        self.trees: list[object] = []
        self.carriers_seen: list[object] = []

    async def ateleport(self, term: object, carrier: object = None) -> object:
        self.carriers_seen.append(carrier)
        self.trees.append(term)
        value, _ = await nu.arun(wire.loads(wire.dumps(term)), nu.Context())
        return value


def _ctx(pool: _StandIn, *tags: object) -> nu.Context:
    return nu.Context().bind(ActorPool, pool, *tags)  # type: ignore[arg-type]


# --- teleport args -----------------------------------------------------------


async def test_args_cross_with_the_body():
    pool = _StandIn()
    tree = nu.let(
        lambda seed: cluster.teleport(lambda a, b: nu.Add(a, b), C0, a=seed * 2, b=1), seed=20
    )
    assert (await nu.arun(tree, _ctx(pool)))[0] == 41
    assert pool.carriers_seen == [C0]


async def test_a_tree_body_with_no_args():
    pool = _StandIn()
    body = nu.Add(1, 2)
    assert (await nu.arun(cluster.teleport(body, C0), _ctx(pool)))[0] == 3
    assert pool.trees[0] is body


async def test_a_tagged_pool_through_the_facade():
    pool = _StandIn()
    tree = cluster.Pool("gpu").teleport(nu.Add(2, 3), C0)
    assert (await nu.arun(tree, _ctx(pool, "gpu")))[0] == 5


async def test_carrier_and_body_are_positional_so_a_parameter_can_take_their_names():
    pool = _StandIn()
    tree = cluster.teleport(lambda carrier, body: nu.Add(carrier, body), C0, carrier=1, body=2)
    assert (await nu.arun(tree, _ctx(pool)))[0] == 3


async def test_the_caller_context_does_not_cross():
    pool = _StandIn()
    tree = nu.let(lambda outer: cluster.teleport(nu.Add(outer, 1), C0), outer=1)
    with pytest.raises(LookupError):
        await nu.arun(tree, _ctx(pool))


def test_args_are_checked_at_build():
    with pytest.raises(TypeError, match="no value for"):
        cluster.teleport(lambda a: a, C0)
    with pytest.raises(TypeError, match="a tree body takes no values"):
        cluster.teleport(nu.Add(1, 2), C0, a=1)


def test_teleport_refuses_the_sync_runner():
    pool = _StandIn()
    with pytest.raises(protocol.Unsupported, match="sync"):
        nu.run(cluster.teleport(nu.Add(1, 2), C0), _ctx(pool))


# --- terms -----------------------------------------------------------------------


def test_the_facade_the_op_and_the_atom_build_equal_terms():
    facade = cluster.Pool()
    h = nu.Literal({"kind": "cluster", "run": "cluster:x:r0", "carrier": "cluster:x:c0"})
    equal = nu.tree.equal
    assert equal(facade.launch(), cluster.launch())
    assert equal(nu.tree.children(cluster.launch())[0], protocol.Launch(ActorPoolRef()))
    assert equal(facade.dispatch(nu.Add(1, 2)), cluster.dispatch(nu.Add(1, 2)))
    assert equal(facade.stop(h, 1.0), cluster.stop(h, 1.0))
    assert equal(facade.kill(h), cluster.kill(h))
    assert equal(cluster.kill(h), protocol.Kill(ActorPoolRef(), h))
    assert equal(cluster.Pool("gpu").kill(h), protocol.Kill(ActorPoolRef("gpu"), h))
    generic = protocol.ops.dispatch(ActorPoolRef(), nu.Add(1, 2))
    assert type(nu.tree.children(generic)[0]) is protocol.Dispatch


def test_every_verb_but_the_sync_runner():
    assert cluster.Pool.kind == "cluster"
    assert cluster.Pool.capabilities == frozenset(
        {"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate"}
    )
    assert ActorPool.async_only


def test_the_pool_is_built_without_ray():
    pool = ActorPool(name="x", node="blue", num_gpus=1, resources={"gpu24": 1})
    options = pool._options("nu-x")
    assert options["max_restarts"] == 0
    assert options["max_task_retries"] == 0
    assert options["resources"] == {"gpu24": 1, "node:blue": 0.001}
    assert options["num_gpus"] == 1
    assert "lifetime" not in options
    assert ActorPool(detached=True)._options("nu-x")["lifetime"] == "detached"


@pytest.mark.parametrize("knob", ["max_restarts", "max_task_retries"])
def test_restarts_are_refused(knob):
    with pytest.raises(ValueError, match="restarts off"):
        ActorPool(**{knob: 1})
    with pytest.raises(ValueError, match="restarts off"):
        ActorPool(**{knob: -1})


def test_the_preset_builds_without_ray():
    term = cluster.pool(ctx=None, resources={"gpu24": 1}, tags=("gpu",), body=nu.Add(1, 1))
    assert isinstance(term, nu.Provide)


def test_the_module_ref_names_the_pool():
    assert cluster.ActorPoolRef.fabric is ActorPool
