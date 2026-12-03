"""The capability table matches every pool, the gates hold, and the four modules share one shape."""

from __future__ import annotations

import importlib
import inspect

import pytest

import nu
from nustd import pool as protocol
from nustd.pool import CAPS, REQUIRED, Ids, PoolFabric, RunHandle, Unsupported, has, require


TABLE = {
    "mp": {"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate", "sync"},
    "cluster": {"revoke", "interrupt", "cancel", "stop", "kill", "reap", "isolate"},
    "threads": {"revoke", "interrupt", "stop", "sync"},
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


@pytest.mark.parametrize("kind", KINDS)
def test_every_pool_has_the_same_layout(kind):
    fabric = module(kind).Pool.fabric
    assert fabric.__module__ == f"nustd.pool.pools.{kind}.fabric"
    for top in ("refs", "ops", "facade", "presets"):
        importlib.import_module(f"nustd.pool.pools.{kind}.{top}")
    with pytest.raises(ImportError):
        importlib.import_module(f"nustd.pool.pools.{kind}.interactions")


def test_the_protocol_has_its_surface_on_top_and_its_implementation_under_fabric():
    assert PoolFabric.__module__ == "nustd.pool.fabric"
    for name in ("handle", "book", "records", "signal", "errors"):
        importlib.import_module(f"nustd.pool.fabric.{name}")
        with pytest.raises(ImportError):
            importlib.import_module(f"nustd.pool.{name}")
    for name in ("Unsupported", "UnknownHandle", "CarrierGone", "PoolClosed", "Cancelled"):
        assert getattr(protocol, name).__module__ == "nustd.pool.fabric.errors"
    for name in ("RunStatus", "CarrierStatus"):
        assert getattr(protocol, name).__module__ == "nustd.pool.fabric.records"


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
            "facade",
            "interactions",
            "ops",
            "refs",
            "fabric",
            "fabric.book",
            "fabric.errors",
            "fabric.handle",
            "fabric.records",
            "fabric.signal",
        )
    )
    assert "import nustd.pool.pools" not in source
    assert "from nustd.pool.pools" not in source
    for name in (*(n for pair in NAMES.values() for n in pair), "RayCluster"):
        assert name not in source, f"the protocol names {name}"
    for kind in KINDS:
        assert f"nustd.pool.pools.{kind}" not in source


def test_a_class_with_an_unknown_cap_is_refused():
    with pytest.raises(TypeError, match="unknown caps"):

        class _Bad(PoolFabric):
            capabilities = frozenset({"workers"})


class _Bare(PoolFabric):
    kind = "bare"
    capabilities = frozenset({"interrupt"})

    def __init__(self) -> None:
        self.ids = Ids()

    def run(self) -> RunHandle:
        """A run handle this instance issued."""
        return self.ids.run(self.ids.carrier(self.kind))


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
    bare = _Bare()
    with pytest.raises(NotImplementedError):
        getattr(bare, verb)(*([bare.run()] if verb == "status" else []))


async def test_every_async_verb_on_the_base_raises():
    bare = _Bare()
    for name in ("arevoke", "acancel", "akill", "astop"):
        with pytest.raises(Unsupported):
            await getattr(bare, name)(bare.run())
    with pytest.raises(NotImplementedError):
        await bare.alaunch()
    for name in ("adispatch", "ateleport"):
        with pytest.raises(NotImplementedError):
            await getattr(bare, name)(nu.Add(1, 1))
    for name in ("ainterrupt", "await_exit"):
        with pytest.raises(NotImplementedError):
            await getattr(bare, name)(bare.run())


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

    carrier = protocol.CarrierHandle(kind="bare", carrier="bare:x:c0")
    run = protocol.RunHandle(carrier, run="bare:x:r0")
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
RUN = protocol.RunHandle(kind="x", carrier="x:0:c0", run="x:0:r0", owner="0")


def _public(obj: object) -> set[str]:
    return {name for name in dir(obj) if not name.startswith("_")}


def test_every_facade_exposes_the_same_names():
    names = {kind: _public(module(kind).Pool) for kind in KINDS}
    assert all(found == names["mp"] for found in names.values()), names


@pytest.mark.parametrize("kind", KINDS)
def test_every_module_has_every_op_with_the_same_signature(kind):
    mod = module(kind)
    reference = module("mp")
    for op in OPS:
        assert op in mod.__all__, f"{kind} does not export {op}"
        mine = inspect.signature(getattr(mod, op))
        theirs = inspect.signature(getattr(reference, op))
        assert list(mine.parameters) == list(theirs.parameters), (kind, op)
    for name in (*SHARED, *NAMES[kind]):
        assert name in mod.__all__, f"{kind} does not export {name}"
    assert "Workers" not in mod.__all__ and "Executor" not in mod.__all__


@pytest.mark.parametrize("kind", KINDS)
def test_a_module_op_is_the_facade_with_no_tag(kind):
    mod = module(kind)
    handle = protocol.RunHandle(kind=kind, carrier=f"{kind}:x:c0", run=f"{kind}:x:r0")
    pairs = [
        (mod.launch(), mod.Pool().launch()),
        (mod.carriers(), mod.Pool().carriers()),
        (mod.dispatch(nu.Delay(0)), mod.Pool().dispatch(nu.Delay(0))),
        (mod.teleport(nu.Add(1, 1)), mod.Pool().teleport(nu.Add(1, 1))),
        (mod.status(handle), mod.Pool().status(handle)),
        (mod.wait(handle, 1.0), mod.Pool().wait(handle, 1.0)),
    ]
    for op, facade in pairs:
        assert nu.tree.equal(op, facade)
    ref = nu.tree.children(mod.launch())[0]._children[0]
    assert type(ref) is mod.Pool.ref
    assert nu.tree.equal(ref, mod.Pool.ref())


@pytest.mark.parametrize("kind", KINDS)
def test_the_atoms_live_in_the_protocol_only(kind):
    mod = module(kind)
    for atom in ATOMS:
        assert atom not in mod.__all__ and not hasattr(mod, atom), (kind, atom)
        assert not hasattr(importlib.import_module(f"nustd.pool.pools.{kind}.ops"), atom)
    built = nu.tree.children(mod.launch())[0]
    assert type(built) is protocol.Launch


def test_every_atom_takes_the_pool_ref_explicitly():
    for atom in ATOMS:
        params = list(inspect.signature(getattr(protocol, atom).__init__).parameters.values())
        first = params[1]
        assert first.name == "pool" and first.default is inspect.Parameter.empty, atom
        assert getattr(protocol, atom).__subclasses__() == [], f"{atom} is subclassed"
    with pytest.raises(TypeError, match="names no pool"):
        protocol.Launch(None)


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


# Every fabric answers the same verbs with the same parameters, sync and async.
VERBS = (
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
    "probe",
    "reap",
)
# Knobs every preset takes; each pool adds its own (spares, num_cpus, strict, ...).
KNOBS = ("ctx", "name", "limit", "grace", "tags", "body")
# Names a module may export beyond the shared ones: its fabric and ref (and, for
# cluster, the Ray connection it runs inside).
OWN = {kind: set(NAMES[kind]) for kind in KINDS}
OWN["cluster"] |= {"RayCluster", "RayClusterRef"}


def _params(fn: object) -> list[str]:
    return list(inspect.signature(fn).parameters)


@pytest.mark.parametrize("kind", KINDS)
def test_every_fabric_takes_the_same_verbs(kind):
    fabric = module(kind).Pool.fabric
    reference = module("mp").Pool.fabric
    for verb in VERBS:
        assert _params(getattr(fabric, verb)) == _params(getattr(reference, verb)), (kind, verb)
        if verb in ("probe", "reap"):
            continue
        averb = "await_" if verb == "wait" else f"a{verb}"
        mine = getattr(fabric, averb, None)
        if mine is not None:
            assert _params(mine) == _params(getattr(reference, averb)), (kind, averb)


@pytest.mark.parametrize("kind", KINDS)
def test_every_preset_and_fabric_takes_keywords_only(kind):
    mod = module(kind)
    preset = inspect.signature(mod.pool).parameters
    for knob in KNOBS:
        assert knob in preset, f"{kind}.pool has no {knob}"
    assert "init" not in preset and "max_workers" not in preset
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in preset.values()), kind
    made = inspect.signature(mod.Pool.fabric.__init__).parameters
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for n, p in made.items() if n != "self"), (
        kind
    )
    assert {k for k in KNOBS if k not in ("tags", "body")} <= set(made)


@pytest.mark.parametrize("kind", KINDS)
def test_every_module_exports_the_same_names_and_the_protocols_errors(kind):
    mod = module(kind)
    shared = set(module("mp").__all__) - OWN["mp"]
    assert set(mod.__all__) - OWN[kind] == shared, kind
    for name in (
        "Unsupported",
        "UnknownHandle",
        "PoolClosed",
        "CarrierGone",
        "Cancelled",
        "RunStatus",
        "CarrierStatus",
    ):
        assert getattr(mod, name) is getattr(protocol, name), (kind, name)
