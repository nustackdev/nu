"""Tests for ``Without``: the bracket that hides a binding from its body.

Inside the body the type reads as never bound (``ctx.get`` raises, ``has`` and
``FabricRef.exists`` are False, tagged and guarded bindings included); siblings
and what runs after still see it. Covered on both runtimes, nested, under
``With``, over a stream body, pickled and teleported to a worker, and for the
case the web host needs: a ui Session kept away from a run.
"""

from __future__ import annotations

import asyncio
from typing import ClassVar

import pytest
from _support.pool_carriers import Marker

import nu
from nu.context import FabricRef, Provide, With, Without
from nu.lang import Context, wire
from nustd.ui import Session


class Store(nu.Fabric):
    """A fake fabric, bound around the trees under test."""


class LocalStore(Store):
    """A fabric that binds as ``Store``, the way a host binds its concrete one."""

    _nu_bind_as = Store


SEES = FabricRef(Store).exists()


def _around(body: nu.Nu) -> nu.Nu:
    """``body`` with a ``Store`` bound around it."""
    return Provide(Store, body=body)


# --- the Context frame ---------------------------------------------------------


def test_unbind_hides_every_binding_of_the_type():
    ctx = Context().bind(Store, "plain").bind(Store, "a", "tag").lazy(Store, lambda: "lazy", "l")
    ctx = ctx.bind(Store, "guarded", shard=lambda site: True)
    hidden = ctx.unbind(Store)
    assert hidden.has(Store) is False
    assert hidden.has(Store, "tag") is False
    assert hidden.predicates(Store) == []
    with pytest.raises(LookupError, match="No binding for: Store"):
        hidden.get(Store)
    with pytest.raises(LookupError):
        hidden.get(Store, "tag")
    with pytest.raises(LookupError):
        hidden.get(Store, site=1)
    assert ctx.get(Store) == "plain"
    assert ctx.was_opened(Store, "l") is False


def test_unbind_leaves_other_types_and_later_bindings_alone():
    ctx = Context().bind(Store, "outer").bind(dict, {"k": 1}).unbind(Store)
    assert ctx.get(dict) == {"k": 1}
    assert ctx.bind(Store, "inner").get(Store) == "inner"
    assert ctx.bind(Store, "inner").unbind(Store).has(Store) is False
    assert repr(ctx) == "Context([Store, dict, -Store])"


# --- the bracket on a tree -------------------------------------------------------


def test_the_body_cannot_see_it_and_siblings_and_after_can():
    tree = _around(nu.List.of(SEES, Without(Store, SEES), SEES))
    assert nu.run(tree)[0] == [True, False, True]


async def test_the_body_cannot_see_it_under_arun():
    tree = _around(nu.List.of(SEES, Without(Store, SEES), SEES))
    assert (await nu.arun(tree))[0] == [True, False, True]


def test_without_nothing_bound_is_harmless():
    assert nu.run(Without(Store, SEES))[0] is False
    assert nu.run(Without(Store, nu.Add(1, 2)))[0] == 3


def test_a_provide_inside_the_body_binds_again():
    tree = _around(Without(Store, nu.List.of(SEES, Provide(Store, body=SEES), SEES)))
    assert nu.run(tree)[0] == [False, True, False]


def test_nested_brackets_restore_in_order():
    inner = Provide(Store, body=nu.List.of(SEES, Without(Store, SEES), SEES))
    tree = _around(nu.List.of(Without(Store, nu.List.of(SEES, inner, SEES)), SEES))
    assert nu.run(tree)[0] == [[False, [True, False, True], False], True]


def test_it_hides_what_provide_binds_through_bind_as():
    tree = Provide(LocalStore, body=nu.List.of(SEES, Without(LocalStore, SEES)))
    assert nu.run(tree)[0] == [True, False]


def test_it_composes_inside_with():
    tree = With(Provide(Store), Without(Store), body=SEES)
    assert nu.run(tree)[0] is False
    tree = With(Without(Store), Provide(Store), body=SEES)
    assert nu.run(tree)[0] is True


def test_a_computed_class_is_checked_when_it_opens():
    assert nu.run(_around(Without(nu.Literal(Store), SEES)))[0] is False
    with pytest.raises(TypeError, match="Without takes a class"):
        nu.run(Without(nu.Literal("Store"), SEES))
    with pytest.raises(TypeError, match="Without takes a class"):
        Without("Store", SEES)  # type: ignore[arg-type]


async def test_a_stream_body_stays_narrowed_across_pulls():
    stream = Without(Store, nu.Map(nu.Iter([1, 2]), lambda _: SEES))
    agen, _ = await nu.arun(_around(stream))
    got = []
    async for v in agen:
        got.append(v)
        await asyncio.sleep(0)
    assert got == [False, False]


def test_enter_outside_a_tree_yields_the_narrowed_context():
    ctx = Context().bind(Store, Store())
    with Without(Store)._enter(ctx) as inner:
        assert inner.has(Store) is False
    assert ctx.has(Store) is True


# --- workers ------------------------------------------------------------------


def test_it_pickles_and_runs_the_same_after():
    tree = _around(nu.List.of(SEES, Without(Store, SEES), SEES))
    back = wire.loads(wire.dumps(tree))
    assert nu.tree.equal(back, tree)
    assert nu.run(back)[0] == [True, False, True]


@pytest.mark.slow
def test_it_runs_teleported_to_a_worker():
    from nustd.pool import Launch, Teleport
    from nustd.pool.pools.mp import ProcessPool, ProcessPoolRef

    class Local(nu.Shape):
        w = nu.mem.IntRef.slot()

    sees = FabricRef(Marker).exists()
    shipped = Provide(Marker, body=nu.List.of(sees, Without(Marker, sees), sees))
    pool = ProcessPoolRef()
    tree = Provide(
        ProcessPool,
        kwargs={"name": "nu-test-without"},
        body=nu.mem.let(Local, Teleport(pool, shipped, Local.w), w=Launch(pool)),
    )
    assert nu.run(tree)[0] == [True, False, True]


# --- the web host case: a ui Session kept away from a run ----------------------------


class _Recording:
    """A Session stand in: records every frame a ref sends."""

    def __init__(self) -> None:
        self.frames: list = []

    async def send(self, frame: object) -> None:
        self.frames.append(frame)


class _Own(_Recording):
    """The Session a narrowed body brings itself, bound as ``Session``."""

    _nu_bind_as = Session
    frames_seen: ClassVar[list] = []

    async def send(self, frame: object) -> None:
        _Own.frames_seen.append(frame)


def _text_ref() -> object:
    from nustd.ui import Column, TextRef

    page = type("WPage", (Column,), {"t": TextRef.slot()})
    app = type("WApp", (nu.Shape,), {"page": page.slot()})
    return app.page.t


async def test_a_ui_session_is_unbound_for_the_body_only():
    text = _text_ref()
    tab = _Recording()
    ctx = Context().bind(Session, tab)

    seen = FabricRef(Session).exists()
    tree = nu.List.of(seen, Without(Session, seen), seen)
    assert (await nu.arun(tree, ctx))[0] == [True, False, True]

    with pytest.raises(LookupError, match="No binding for: Session"):
        await nu.arun(Without(Session, text.set("leak")), ctx)
    assert tab.frames == []


async def test_a_narrowed_body_draws_only_through_its_own_session():
    text = _text_ref()
    tab = _Recording()
    _Own.frames_seen.clear()
    steps = nu.Sequential(
        text.set("before"),
        Without(Session, Provide(_Own, body=text.set("inner"))),
        text.set("after"),
    )
    await nu.arun(steps, Context().bind(Session, tab))
    assert [f.payload for f in tab.frames] == [{"value": "before"}, {"value": "after"}]
    assert [f.payload for f in _Own.frames_seen] == [{"value": "inner"}]
