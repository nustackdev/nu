"""The capability table matches every pool, the gates hold, and the four modules share one shape."""

from __future__ import annotations

import importlib
import inspect

import pytest

import nu
from nustd import pool as protocol
from nustd.pool import CAPS, REQUIRED, PoolFabric, Unsupported, has, require


TABLE = {
    "mp": {"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate", "sync"},
    "cluster": {"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate"},
    "threads": {"revoke", "interrupt", "sync"},
    "tasks": {"revoke", "interrupt", "cancel", "stop"},
}
NAMES = {
    "mp": ("ProcessPool", "ProcessPoolRef"),
    "cluster": ("ActorPool", "ActorPoolRef"),
    "threads": ("ThreadPool", "ThreadPoolRef"),
    "tasks": ("TaskPool", "TaskPoolRef"),
}
KINDS = sorted(TABLE)


def module(kind: str) -> object:
    return importlib.import_module(f"nustd.pool.pools.{kind}")


@pytest.mark.parametrize("kind", KINDS)
def test_the_table_matches_the_class(kind):
    fabric_name, ref_name = NAMES[kind]
    mod = module(kind)
    fabric = getattr(mod, fabric_name)
    assert fabric.kind == kind
    assert set(fabric.capabilities) == TABLE[kind]
    assert mod.Pool.fabric is fabric
    assert getattr(mod, ref_name).fabric is fabric
    assert mod.Pool.ref is getattr(mod, ref_name)
    assert mod.Pool.capabilities == fabric.capabilities and mod.Pool.kind == kind


def test_every_pool_has_carriers():
    assert "workers" not in CAPS
    assert {"launch", "carriers", "dispatch", "teleport", "status", "wait"} == REQUIRED
    for kind in KINDS:
        fabric = module(kind).Pool.fabric
        for verb in REQUIRED:
            assert has(fabric, verb)


def test_the_old_modules_are_gone():
    import nustd

    for name in ("executor", "mp", "cluster", "tasks", "threads"):
        with pytest.raises((ImportError, AttributeError)):
            importlib.import_module(f"nustd.{name}")
        assert not hasattr(nustd, name)


def test_the_protocol_names_no_pool():
    import subprocess
    import sys

    probe = "import sys, nustd.pool; print([m for m in sys.modules if m.startswith('nustd.pool.pools')])"
    out = subprocess.run(  # noqa: S603 - this interpreter, a fixed script
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True, timeout=60
    )
    assert out.stdout.strip() == "[]"
    source = "".join(
        inspect.getsource(importlib.import_module(f"nustd.pool.{m}"))
        for m in (
            "book",
            "errors",
            "fabric",
            "facade",
            "handle",
            "interactions",
            "ops",
            "records",
            "refs",
            "signal",
        )
    )
    assert "import nustd.pool.pools" not in source
    assert "from nustd.pool.pools" not in source


def test_a_class_with_an_unknown_cap_is_refused():
    with pytest.raises(TypeError, match="unknown caps"):

        class _Bad(PoolFabric):
            capabilities = frozenset({"workers"})


class _Bare(PoolFabric):
    kind = "bare"
    capabilities = frozenset({"interrupt"})


@pytest.mark.parametrize(
    "call",
    [
        lambda f: f.cancel({}),
        lambda f: f.kill({}),
        lambda f: f.revoke({}),
        lambda f: f.stop({}),
        lambda f: _Bare.probe({}),
        lambda f: _Bare.reap({}),
    ],
)
def test_a_verb_whose_cap_is_missing_raises_unsupported(call):
    with pytest.raises(Unsupported):
        call(_Bare())


@pytest.mark.parametrize("verb", ["status", "carriers"])
def test_a_required_verb_not_built_raises_not_implemented(verb):
    with pytest.raises(NotImplementedError):
        getattr(_Bare(), verb)(*([{}] if verb == "status" else []))


async def test_every_async_verb_on_the_base_raises():
    bare = _Bare()
    for name in ("arevoke", "acancel", "akill", "astop"):
        with pytest.raises(Unsupported):
            await getattr(bare, name)({})
    for name in ("alaunch", "adispatch", "ateleport", "ainterrupt"):
        with pytest.raises((NotImplementedError, Unsupported)):
            await getattr(bare, name)({})


def test_has_and_require():
    assert has(_Bare, "dispatch") and has(_Bare, "launch") and has(_Bare, "carriers")
    assert has(_Bare, "interrupt") and not has(_Bare, "cancel")
    with pytest.raises(Unsupported, match="'kill'"):
        require(_Bare, "kill")
    assert set().union(*TABLE.values()) <= CAPS


def test_a_static_ref_gates_at_build():
    class BareRef(protocol.PoolRef):
        fabric = _Bare

    with pytest.raises(Unsupported):
        protocol.Cancel(BareRef(), nu.Literal({}))
    with pytest.raises(Unsupported):
        protocol.Kill(BareRef(), nu.Literal({}))
    protocol.Interrupt(BareRef(), nu.Literal({}))  # has it: builds
    protocol.Launch(BareRef())  # every pool has carriers: builds
    protocol.Dispatch(BareRef(), nu.Add(1, 1), nu.Literal({"kind": "bare", "carrier": "c"}))


def test_shapes_are_refused_at_build():
    class BareRef(protocol.PoolRef):
        fabric = _Bare

    carrier = {"kind": "bare", "carrier": "bare:x:c0"}
    run = {**carrier, "run": "bare:x:r0"}
    with pytest.raises(Unsupported, match="run handle"):
        protocol.Interrupt(BareRef(), carrier)
    with pytest.raises(Unsupported, match="carrier handle"):
        protocol.Dispatch(BareRef(), nu.Add(1, 1), run)
    with pytest.raises(Unsupported, match="carrier handle"):
        protocol.Teleport(BareRef(), nu.Add(1, 1), run)


# --- one shape across the four ---------------------------------------------------------

OPS = (
    "launch",
    "carriers",
    "dispatch",
    "teleport",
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
ATOMS = (
    "Launch",
    "Carriers",
    "Dispatch",
    "Teleport",
    "Revoke",
    "Interrupt",
    "Cancel",
    "Stop",
    "Kill",
    "Status",
    "Wait",
)
SHARED = (
    "Pool",
    "pool",
    "RunStatus",
    "CarrierStatus",
    "Unsupported",
    "UnknownHandle",
    "PoolClosed",
    "CarrierGone",
    "Cancelled",
    "ops",
    "presets",
)
RUN = {"kind": "x", "carrier": "x:0:c0", "run": "x:0:r0", "owner": "0"}


def _public(obj: object) -> set[str]:
    return {name for name in dir(obj) if not name.startswith("_")}


def test_every_facade_exposes_the_same_names():
    names = {kind: _public(module(kind).Pool) for kind in KINDS}
    assert all(found == names["mp"] for found in names.values()), names


@pytest.mark.parametrize("kind", KINDS)
def test_every_module_has_every_op_and_atom_with_the_same_signature(kind):
    mod = module(kind)
    reference = module("mp")
    for op in OPS:
        assert op in mod.__all__, f"{kind} does not export {op}"
        mine = inspect.signature(getattr(mod, op))
        theirs = inspect.signature(getattr(reference, op))
        assert list(mine.parameters) == list(theirs.parameters), (kind, op)
    for name in (*ATOMS, *SHARED, *NAMES[kind]):
        assert name in mod.__all__, f"{kind} does not export {name}"
    for atom in ATOMS:
        assert issubclass(getattr(mod, atom), getattr(protocol, atom))
    assert "Workers" not in mod.__all__ and "Executor" not in mod.__all__


@pytest.mark.parametrize("kind", KINDS)
def test_every_missing_verb_raises_unsupported_from_the_module_op_and_the_facade(kind):
    mod = module(kind)
    caps = mod.Pool.capabilities
    calls = {
        "revoke": lambda m: m.revoke(RUN),
        "interrupt": lambda m: m.interrupt(RUN),
        "cancel": lambda m: m.cancel(RUN),
        "stop": lambda m: m.stop(RUN),
        "kill": lambda m: m.kill(RUN),
    }
    for verb, call in calls.items():
        if verb in caps:
            call(mod)
            call(mod.Pool())
            continue
        with pytest.raises(Unsupported):
            call(mod)
        with pytest.raises(Unsupported):
            call(mod.Pool())
    # Every pool has carriers: these always build.
    mod.launch()
    mod.carriers()
    mod.teleport(nu.Delay(0), {"kind": kind, "carrier": "c"})
    mod.dispatch(nu.Delay(0), {"kind": kind, "carrier": "c"})
