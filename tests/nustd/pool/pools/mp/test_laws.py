"""The law gate over ``nustd.pool.pools.mp`` trees. No processes: this is compile-time only."""

from __future__ import annotations

import pytest
from _support.pool_carriers import Marker

import nu
from nu.lang.attributes import Cardinality, Sort
from nu.lang.sentinels import UNSET
from nustd.pool import (
    Cancel,
    Carriers,
    Dispatch,
    Interrupt,
    Kill,
    Launch,
    Revoke,
    Status,
    Stop,
    Teleport,
    Wait,
)
from nustd.pool.pools import mp
from nustd.pool.pools.mp import ProcessPool, ProcessPoolRef, pool


MP = ProcessPoolRef()


class Scratch(nu.Shape):
    """Where these trees put what they read, and the carrier they address."""

    n = nu.mem.ObjectRef.slot()
    m = nu.mem.ObjectRef.slot()
    w = nu.mem.ObjectRef.slot()
    j = nu.mem.ObjectRef.slot()
    s = nu.mem.ObjectRef.slot()
    c = nu.mem.ObjectRef.slot()
    ws = nu.mem.ObjectRef.slot()


RESIDENT = nu.ForeverDo(nu.DelayedDo(0.01, Scratch.n.set(1)))


def _provided(body: nu.Nu) -> nu.Nu:
    return nu.Provide(ProcessPool, kwargs={"name": "laws"}, body=body)


TREES = {
    "launch": _provided(Scratch.w.set(Launch(MP))),
    "launch_with_ctx": _provided(
        Scratch.w.set(Launch(MP, ctx=nu.Provide(Marker, kwargs={}))),
    ),
    "dispatch": _provided(Dispatch(MP, RESIDENT, Scratch.w)),
    "dispatch_job_id": _provided(Scratch.j.set(Dispatch(MP, RESIDENT, Scratch.w))),
    "dispatch_command_body": _provided(
        Dispatch(MP, Scratch.n.set(1), Scratch.w),
    ),
    "cancel": _provided(Cancel(MP, run=Scratch.j)),
    "cancel_carrier": _provided(Cancel(MP, run=Scratch.w)),
    "revoke": _provided(Scratch.c.set(Revoke(MP, run=Scratch.j))),
    "dispatch_owned_carrier": _provided(Scratch.j.set(Dispatch(MP, RESIDENT))),
    "interrupt": _provided(Interrupt(MP, run=Scratch.w)),
    "stop": _provided(Scratch.s.set(Stop(MP, target=Scratch.w))),
    "stop_with_grace": _provided(Stop(MP, target=Scratch.w, grace=0.5)),
    "teleport_scalar": _provided(Teleport(MP, nu.Add(1, 2), Scratch.w)),
    "teleport_command": _provided(
        Teleport(MP, Scratch.n.set(1), Scratch.w),
    ),
    "kill": _provided(Kill(MP, target=Scratch.w)),
    "status": _provided(Scratch.s.set(Status(MP, target=Scratch.w))),
    "wait": _provided(Scratch.c.set(Wait(MP, target=Scratch.w))),
    "wait_with_timeout": _provided(Scratch.c.set(Wait(MP, target=Scratch.w, timeout=0.5))),
    "preset": pool(name="laws", spares=1, body=Scratch.w.set(Launch(MP))),
    "tagged": pool(
        name="laws",
        tags=("a",),
        body=nu.mem.let(
            Scratch,
            mp.Pool("a").stop(Scratch.w),
            w=mp.Pool("a").launch(),
        ),
    ),
    "carriers": _provided(Scratch.ws.set(nu.Collect(Carriers(MP)))),
    "explicit_pool_ref": _provided(
        nu.mem.let(
            Scratch,
            Teleport(ProcessPoolRef(), nu.Add(1, 1), Scratch.w),
            w=Launch(ProcessPoolRef()),
        ),
    ),
    "facade": _provided(
        nu.mem.let(
            Scratch,
            nu.Sequential(
                mp.Pool().dispatch(RESIDENT, Scratch.w),
                mp.Pool().teleport(Scratch.n.set(1), Scratch.w),
                mp.Pool().cancel(Scratch.j),
                mp.Pool().revoke(Scratch.j),
                mp.Pool().interrupt(Scratch.w),
                mp.Pool().stop(Scratch.w, 1.0),
                mp.Pool().kill(Scratch.w),
            ),
            w=mp.Pool().launch(),
        ),
    ),
    "facade_reads": _provided(
        nu.Sequential(
            Scratch.s.set(mp.Pool().status(Scratch.w)),
            Scratch.c.set(mp.Pool().wait(Scratch.w, 0.1)),
            Scratch.ws.set(nu.Collect(mp.Pool().carriers())),
        ),
    ),
    "dispatch_forever_body": _provided(
        Dispatch(MP, nu.ForeverDo(Scratch.n.set(1)), Scratch.w),
    ),
    "whole_lifecycle": _provided(
        nu.mem.let(
            Scratch,
            nu.Sequential(
                Teleport(MP, Scratch.n.set(0), Scratch.w),
                Dispatch(MP, RESIDENT, Scratch.w),
                Interrupt(MP, run=Scratch.w),
                Stop(MP, target=Scratch.w),
                Kill(MP, target=Scratch.w),
            ),
            w=Launch(MP),
        ),
    ),
}


@pytest.mark.parametrize("name", sorted(TREES))
def test_validate_passes(name):
    nu.validate(nu.compile(TREES[name]))


def _body(node: nu.Nu) -> object:
    """The body a Dispatch holds as data: the value of its third, Literal child."""
    held = nu.tree.children(node)[2]
    assert isinstance(held, nu.Literal)
    return held.value


def test_dispatching_a_query_is_allowed():
    """A dispatched body's value is dropped by design, whatever it yields."""
    assert _body(Dispatch(MP, nu.Add(1, 2), Scratch.w)) is not None


def test_dispatching_a_non_nu_body_is_refused():
    with pytest.raises(TypeError, match="needs a Nu body"):
        Dispatch(MP, 42, Scratch.w)


@pytest.mark.parametrize(
    "tree",
    [
        lambda: Kill(nu.Literal(object()), 0),
        lambda: Cancel(nu.Literal(object()), 0),
        lambda: Interrupt(nu.Literal(object()), 0),
    ],
)
def test_a_void_mutator_without_a_ref_in_its_mutation_slot_is_refused(tree):
    """``ref_slots``: a VOID mutator has to land its write through a Ref."""
    with pytest.raises(Exception, match="slot 0 must hold a Ref"):
        nu.validate(nu.compile(tree()))


# --- the sorts --------------------------------------------------------------


def test_dispatch_is_a_scalar_action_yielding_the_job_id():
    """It mutates the pool and yields the run handle ``Cancel`` takes. Not a Flow either way."""
    node = Dispatch(MP, RESIDENT, 7)
    assert isinstance(node, nu.lang.ScalarAction)
    assert not isinstance(node, nu.Flow)
    assert type(node)._attributes["sort"].value is Sort.SCALAR_ACTION
    assert type(node)._attributes["cardinality"].value is Cardinality.SCALAR
    assert type(node)._attributes["mutates"].value == frozenset({0})
    assert "param_slots" not in type(node).__dict__


@pytest.mark.parametrize(
    ("node", "sort", "mutates"),
    [
        (Launch(MP), Sort.SCALAR_ACTION, frozenset({0})),
        (Cancel(MP, run=7), Sort.SCALAR_COMMAND, frozenset({0})),
        (Revoke(MP, run=7), Sort.SCALAR_ACTION, frozenset({0})),
        (Interrupt(MP, run=7), Sort.SCALAR_COMMAND, frozenset({0})),
        (Stop(MP, target=7), Sort.SCALAR_ACTION, frozenset({0})),
        (Kill(MP, target=7), Sort.SCALAR_COMMAND, frozenset({0})),
        (Status(MP, target=7), Sort.SCALAR_QUERY, None),
        (Wait(MP, target=7), Sort.SCALAR_QUERY, None),
        (Carriers(MP), Sort.STREAM_QUERY, None),
    ],
)
def test_each_verb_has_its_sort(node, sort, mutates):
    attributes = type(node)._attributes
    assert attributes["sort"].value is sort
    if mutates is not None:
        assert attributes["mutates"].value == mutates


@pytest.mark.parametrize(
    "body",
    [
        nu.ForeverDo(Scratch.n.set(1)),
        nu.ReactEvery(Scratch.n, Scratch.m.set(1)),
        nu.Sequential(Scratch.n.set(1)),
        Scratch.n.set(1),
    ],
)
def test_a_flow_body_is_accepted_and_the_tree_still_validates(body):
    """The whole point of the Literal: a Flow body a Command could not hold."""
    node = Dispatch(MP, body, Scratch.w)
    assert _body(node) is body
    nu.validate(nu.compile(_provided(node)))


# --- the facade -----------------------------------------------------------


def _same_shape(a: nu.Nu, b: nu.Nu) -> bool:
    """Structural equality by class, fields and children, recursively."""
    return nu.tree.equal(a, b)


def _echo(n: nu.Nu) -> nu.Nu:
    return n


def _bare(n: nu.Nu) -> nu.Nu:
    """The atom under the Form an op wraps it in (``nu.Dict``, ``nu.Object``, ``nu.Bool``)."""
    while isinstance(n, (nu.Dict, nu.Object, nu.Bool)):
        n = nu.tree.children(n)[0]
    return n


FACADE = [
    (lambda p: mp.Pool(p).launch(), lambda p: Launch(p)),
    (lambda p: mp.Pool(p).dispatch(RESIDENT, 7), lambda p: Dispatch(p, RESIDENT, 7)),
    (lambda p: mp.Pool(p).dispatch(_echo, 7, n=1), lambda p: Dispatch(p, _echo, 7, n=1)),
    (lambda p: mp.Pool(p).teleport(RESIDENT, 7), lambda p: Teleport(p, RESIDENT, 7)),
    (lambda p: mp.Pool(p).teleport(_echo, 7, n=1), lambda p: Teleport(p, _echo, 7, n=1)),
    (lambda p: mp.Pool(p).cancel(7), lambda p: Cancel(p, 7)),
    (lambda p: mp.Pool(p).revoke(7), lambda p: Revoke(p, 7)),
    (lambda p: mp.Pool(p).interrupt(7), lambda p: Interrupt(p, 7)),
    (lambda p: mp.Pool(p).stop(7), lambda p: Stop(p, 7)),
    (lambda p: mp.Pool(p).stop(7, 2.0), lambda p: Stop(p, 7, 2.0)),
    (lambda p: mp.Pool(p).kill(7), lambda p: Kill(p, 7)),
    (lambda p: mp.Pool(p).status(7), lambda p: Status(p, 7)),
    (lambda p: mp.Pool(p).wait(7), lambda p: Wait(p, 7)),
    (lambda p: mp.Pool(p).wait(7, 0.5), lambda p: Wait(p, 7, 0.5)),
    (lambda p: mp.Pool(p).carriers(), lambda p: nu.Iterator(Carriers(p))),
]


@pytest.mark.parametrize(("facade", "direct"), FACADE)
def test_the_facade_builds_the_same_term(facade, direct):
    assert _same_shape(_bare(facade(ProcessPoolRef())), direct(ProcessPoolRef()))
    assert _same_shape(_bare(facade(ProcessPoolRef("a"))), direct(ProcessPoolRef("a")))


def test_the_facade_puts_its_ref_in_the_pool_slot():
    ref = ProcessPoolRef()
    facade = mp.Pool(ref)
    assert nu.tree.children(facade.kill(7))[0] is ref
    assert nu.tree.children(_bare(facade.launch()))[0] is ref
    assert nu.tree.children(nu.tree.children(facade.carriers())[0])[0] is ref
    assert nu.tree.children(_bare(facade.stop(7)))[0] is ref
    assert nu.tree.children(_bare(facade.status(7)))[0] is ref
    # Teleport's pool slot is children[1]; the body is children[0] by Span rule.
    assert nu.tree.children(facade.teleport(RESIDENT, 7))[1] is ref


def test_the_facade_dispatch_still_keeps_its_body_as_data():
    assert _body(_bare(mp.Pool().dispatch(RESIDENT, 7))) is RESIDENT


# --- children vs fields -----------------------------------------------------


def test_the_atoms_carry_no_caller_value_in_a_field():
    """The design constraint: ids, targets and the body are children."""
    atoms = [
        Launch(MP, ctx=nu.Provide(Marker, kwargs={})),
        Dispatch(MP, RESIDENT, 7),
        Dispatch(MP, _echo, 7, n=7),
        Teleport(MP, nu.Add(1, 2), 7),
        Teleport(MP, _echo, 7, n=7),
        Cancel(MP, run=7),
        Revoke(MP, run=7),
        Interrupt(MP, run=7),
        Stop(MP, target=7, grace=7),
        Kill(MP, target=7),
        Status(MP, target=7),
        Wait(MP, target=7, timeout=7),
        Carriers(MP),
    ]
    for atom in atoms:
        # A body is a term, and `==` on a term builds a comparison: skip them.
        held = nu.tree.fields(atom)
        assert 7 not in [v for v in held.values() if not isinstance(v, nu.Nu)]
        # The one field is the body's binding (Shape and slots), never a value.
        assert set(held) <= {"_ship"}
    # The pool ref's tag is a config child after the fabric type, so it can be computed.
    assert nu.tree.fields(ProcessPoolRef()) == {}
    assert nu.tree.children(ProcessPoolRef())[1].value is UNSET
    assert nu.tree.children(ProcessPoolRef("a"))[1].value == "a"


def test_the_carrier_id_is_still_a_child_of_dispatch():
    """The body sits after the id, held as data. The id has to stay computable."""
    node = Dispatch(MP, RESIDENT, Scratch.w)
    assert isinstance(nu.tree.children(node)[0], ProcessPoolRef)
    assert isinstance(nu.tree.children(node)[1], nu.mem.ObjectRef)


def test_a_rewrite_carries_the_body_across_unchanged():
    """``evolve`` keeps the Literal child, so the body crosses as the same object."""
    node = Dispatch(MP, RESIDENT, 7)
    variant = node.evolve(children=nu.tree.children(node))
    assert _body(variant) is RESIDENT
    assert nu.tree.children(variant)[-1] is nu.tree.children(node)[-1]


def test_no_walker_reaches_a_dispatched_body():
    """The documented consequence, asserted: the body is not in the tree."""
    tree = _provided(Dispatch(MP, RESIDENT, Scratch.w))
    program = nu.compile(tree)
    assert not any(t is RESIDENT for t in program.terms)
    assert not any(isinstance(t, nu.ForeverDo) for t in program.terms)
    # The render shows it only as a Literal's value, never as a node of its own.
    assert "Literal(ForeverDo(" in str(tree)
    assert "── ForeverDo" not in str(tree)
