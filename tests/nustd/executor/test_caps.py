"""The capability table (spec 2.4) matches every executor class that exists, and the gates hold."""

from __future__ import annotations

import importlib

import pytest

import nu
from nustd import executor
from nustd.cluster.fabric import ActorPool
from nustd.executor import CAPS, ExecutorFabric, Unsupported, has, require
from nustd.mp.resources import WorkerPool
from nustd.tasks.fabric import TaskGroup
from nustd.threads.fabric import ThreadPool


TABLE = {
    "mp": {"revoke", "interrupt", "cancel", "stop", "kill", "workers", "reap", "isolate", "sync"},
    "cluster": {"revoke", "interrupt", "cancel", "stop", "kill", "workers", "reap", "isolate"},
    "tasks": {"revoke", "interrupt", "cancel", "stop"},
    "threads": {"revoke", "interrupt", "sync"},
}


FABRICS: dict[str, type[ExecutorFabric]] = {
    fabric.kind: fabric for fabric in (WorkerPool, ActorPool, TaskGroup, ThreadPool)
}


def test_the_four_fabrics_are_the_table():
    assert set(FABRICS) == set(TABLE)


@pytest.mark.parametrize("kind", sorted(TABLE))
def test_the_table_matches_the_class(kind):
    fabric = FABRICS[kind]
    assert fabric.kind == kind
    assert set(fabric.capabilities) == TABLE[kind]


@pytest.mark.parametrize("kind", sorted(TABLE))
def test_every_kind_has_a_facade_with_the_same_caps(kind):
    fabric = FABRICS[kind]
    module = importlib.import_module(f"nustd.{kind}")
    assert module.Executor.fabric is fabric
    assert module.Executor.capabilities == fabric.capabilities
    assert module.Executor.kind == kind


def test_a_class_with_an_unknown_cap_is_refused():
    with pytest.raises(TypeError, match="unknown caps"):

        class _Bad(ExecutorFabric):
            capabilities = frozenset({"teleportation"})


class _Bare(ExecutorFabric):
    kind = "bare"
    capabilities = frozenset({"interrupt"})


@pytest.mark.parametrize(
    "call",
    [
        lambda f: f.launch(),
        lambda f: f.dispatch(None),
        lambda f: f.cancel({}),
        lambda f: f.kill({}),
        lambda f: f.status({}),
        lambda f: f.workers(),
        lambda f: _Bare.probe({}),
        lambda f: _Bare.reap({}),
    ],
)
def test_every_verb_on_the_base_raises_unsupported(call):
    with pytest.raises(Unsupported):
        call(_Bare())


async def test_every_async_verb_on_the_base_raises_unsupported():
    bare = _Bare()
    for name in ("alaunch", "adispatch", "arevoke", "ainterrupt", "acancel", "akill", "astop"):
        with pytest.raises(Unsupported):
            await getattr(bare, name)({})


def test_has_and_require():
    assert has(_Bare, "dispatch") and has(_Bare, "status") and has(_Bare, "wait")
    assert has(_Bare, "interrupt") and not has(_Bare, "cancel") and not has(_Bare, "launch")
    with pytest.raises(Unsupported, match="'kill'"):
        require(_Bare, "kill")
    assert CAPS >= set().union(*TABLE.values())


def test_a_static_ref_gates_at_build():
    class BareRef(executor.ExecutorRef):
        fabric = _Bare

    with pytest.raises(Unsupported):
        executor.Cancel(BareRef(), nu.Literal({}))
    with pytest.raises(Unsupported):
        executor.Launch(BareRef())
    with pytest.raises(Unsupported):
        executor.Dispatch(
            BareRef(), nu.Add(1, 1), nu.Literal({"kind": "x", "level": "worker", "id": "w"})
        )
    executor.Interrupt(BareRef(), nu.Literal({}))  # has it: builds


# --- one shape across the four (wave 2 coherence) ---------------------------------------

KINDS = sorted(TABLE)
OPS = (
    "launch",
    "workers",
    "teleport",
    "dispatch",
    "revoke",
    "interrupt",
    "cancel",
    "stop",
    "kill",
    "status",
    "wait",
    "interrupted",
    "until_interrupted",
)
# The cap each verb needs; status and wait need none.
GATE = {
    "launch": "workers",
    "workers": "workers",
    "teleport": "workers",
    "status": None,
    "wait": None,
}
HANDLE = {"kind": "x", "level": "task", "id": "x:0:t0", "owner": "0"}
SHARED = (
    "Executor",
    "StatusRecord",
    "Unsupported",
    "UnknownHandle",
    "ExecutorClosed",
    "ops",
    "presets",
)


def _public(obj: object) -> set[str]:
    return {name for name in dir(obj) if not name.startswith("_")}


def test_every_facade_exposes_the_same_names():
    names = {kind: _public(importlib.import_module(f"nustd.{kind}").Executor) for kind in KINDS}
    assert all(found == names["mp"] for found in names.values()), names


@pytest.mark.parametrize("kind", KINDS)
def test_every_module_has_every_op_with_the_same_signature(kind):
    import inspect

    module = importlib.import_module(f"nustd.{kind}")
    reference = importlib.import_module("nustd.mp")
    for op in OPS:
        assert op in module.__all__, f"nustd.{kind} does not export {op}"
        mine = inspect.signature(getattr(module, op))
        theirs = inspect.signature(getattr(reference, op))
        assert list(mine.parameters) == list(theirs.parameters), (kind, op)
    for name in SHARED:
        assert name in module.__all__, f"nustd.{kind} does not export {name}"


@pytest.mark.parametrize("kind", KINDS)
def test_every_missing_verb_raises_unsupported_from_the_module_op_and_the_facade(kind):
    module = importlib.import_module(f"nustd.{kind}")
    caps = module.Executor.capabilities
    calls = {
        "launch": lambda m: m.launch(),
        "workers": lambda m: m.workers(),
        "teleport": lambda m: m.teleport(nu.Delay(0), HANDLE),
        "revoke": lambda m: m.revoke(HANDLE),
        "interrupt": lambda m: m.interrupt(HANDLE),
        "cancel": lambda m: m.cancel(HANDLE),
        "stop": lambda m: m.stop(HANDLE),
        "kill": lambda m: m.kill(HANDLE),
    }
    for verb, call in calls.items():
        cap = GATE.get(verb, verb)
        if cap in caps:
            call(module)
            call(module.Executor())
            continue
        with pytest.raises(Unsupported):
            call(module)
        with pytest.raises(Unsupported):
            call(module.Executor())
    if "workers" not in caps:
        with pytest.raises(Unsupported):
            module.Executor().dispatch(nu.Delay(0), HANDLE)
