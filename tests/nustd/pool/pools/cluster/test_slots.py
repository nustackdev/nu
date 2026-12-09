"""The cluster pool's ``limit`` slots (tier A): every slot taken comes back.

A slot lost for good shows as the pool queue dead: a later run with no
carrier stays ``pending`` until close. Each test loses one the way a user
could (a kill or stop of a queued run's carrier, an actor Ray refuses to
create, a placed teleport that fails off the expected paths), then asks
the pool for one more run and reads the slots in use.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from _support.pool_bodies import cooperative, ok_body
from _support.pool_cases.case_cluster import ensure_ray

import nu
from nustd.pool import carrier_of
from nustd.pool.pools import cluster


if TYPE_CHECKING:
    from collections.abc import Callable


pytestmark = [pytest.mark.ray, pytest.mark.timeout(120)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


facade = cluster.Pool()


def keeper() -> tuple[list, Callable]:
    """A list and a host action that appends what it is given to it."""
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


@nu.host(base=nu.lang.ScalarQuery)
def its_carrier(handle: object) -> object:
    """The carrier a run handle names."""
    return carrier_of(handle)  # type: ignore[arg-type]


@nu.host(base=nu.lang.ScalarQuery)
def slots_used(pool: object) -> object:
    """How many of the pool's ``limit`` slots are taken now."""
    return pool._used  # type: ignore[attr-defined]


@nu.host(base=nu.lang.ScalarQuery)
def kind_of(err: object) -> object:
    """The class name of the exception a caught error carries."""
    return type(getattr(err, "exception", err)).__name__


@nu.host(base=nu.lang.ScalarQuery)
def no_error(value: object) -> object:
    return "no error"


async def arun(body: nu.Nu, **knobs: object) -> None:
    await nu.arun(cluster.pool(name="slots", grace=2.0, body=body, **knobs))  # type: ignore[arg-type]


@pytest.mark.parametrize("end", ["kill", "stop"])
async def test_ending_a_queued_runs_carrier_gives_its_slot_back(end):
    """limit 1: a runs, b waits in the pool queue; b's carrier ended; then c still runs."""
    ender = facade.kill if end == "kill" else facade.stop
    seen, keep = keeper()
    await arun(
        nu.let(
            lambda a, b: nu.Sequential(
                nu.Delay(0.5),
                ender(its_carrier(b)),
                keep(facade.status(b)),
                facade.interrupt(a),
                keep(facade.wait(a, 30)),
                nu.Delay(1.0),
                nu.let(
                    lambda c: nu.Sequential(keep(facade.wait(c, 20)), keep(slots_used(facade.at))),
                    c=facade.dispatch(ok_body()),
                ),
            ),
            a=facade.dispatch(cooperative()),
            b=facade.dispatch(ok_body()),
        ),
        limit=1,
    )
    queued, a_end, c_end, used = seen
    assert (queued.state, queued.exit) == ("ended", "revoked"), queued
    assert a_end.exit == "interrupted", a_end
    assert c_end.exit == "ok", f"the pool queue is dead, a slot was lost: {c_end}"
    assert used <= 1, used


@pytest.mark.parametrize("verb", ["dispatch", "teleport"])
async def test_an_actor_ray_refuses_to_create_gives_its_slot_back(verb):
    """limit 1, a resource Ray refuses at the create call: each run fails, none waits forever."""
    send = facade.dispatch if verb == "dispatch" else facade.teleport
    seen, keep = keeper()

    def attempt() -> nu.Nu:
        tried = nu.TryCatch(no_error(send(nu.Add(1, 1))), catch=lambda err: kind_of(err))
        return keep(nu.Timeout(20.0, tried, on_timeout=nu.Delay(0)))

    await arun(
        nu.Sequential(attempt(), attempt(), attempt(), keep(slots_used(facade.at))),
        limit=1,
        resources={"CPU": 1},  # Ray refuses CPU as a custom resource, at the create call
    )
    *errors, used = seen
    assert errors == ["CarrierGone"] * 3, f"a run waited behind a slot nobody holds: {seen}"
    assert used == 0, used


@nu.host(base=nu.lang.ScalarQuery)
def a_lock() -> object:
    """A value no pickle carries back."""
    import threading

    return threading.Lock()


async def test_a_placed_teleport_whose_value_cannot_cross_gives_its_slot_back():
    """limit 1: a teleport fails off the expected paths; the next one still gets the slot."""
    seen, keep = keeper()
    await arun(
        nu.Sequential(
            keep(nu.TryCatch(no_error(facade.teleport(a_lock())), catch=lambda err: kind_of(err))),
            keep(nu.Timeout(20.0, facade.teleport(nu.Add(1, 1)), on_timeout=nu.Delay(0))),
            nu.Delay(1.0),
            keep(slots_used(facade.at)),
        ),
        limit=1,
    )
    error, again, used = seen
    assert error != "no error", seen
    assert again == 2, f"the pool's one slot never came back ({again}) after {error}"
    assert used == 0, used


async def test_a_placed_teleport_cancelled_while_its_actor_is_never_placed_gives_its_slot_back():
    seen, keep = keeper()
    await arun(
        nu.Sequential(
            keep(nu.Timeout(1.0, facade.teleport(nu.Add(1, 1)), on_timeout=nu.Delay(0))),
            nu.Delay(4.0),
            keep(slots_used(facade.at)),
        ),
        limit=1,
        resources={"nope": 1},
        ready_timeout=60.0,
    )
    assert seen == [None, 0], f"the cancelled launch still holds its slot: {seen}"


async def test_a_failed_read_of_the_ray_connection_is_not_ray_gone(monkeypatch):
    """Reading which Ray the pool is on can fail (a Ray Client call): the pool's carriers live on."""
    import ray.runtime_context as rc

    def broken() -> object:
        raise ConnectionError("the client server did not answer")

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def break_reads(_what: object) -> None:
        monkeypatch.setattr(rc, "get_runtime_context", broken)

    seen, keep = keeper()
    await arun(
        nu.let(
            lambda c: nu.Sequential(
                break_reads("ray connection reads"),
                nu.Delay(1.2),  # past the pool's poll for Ray gone
                keep(facade.status(c)),
                keep(facade.teleport(nu.Add(1, 1), c)),
            ),
            c=facade.launch(),
        ),
    )
    status, value = seen
    assert status.state != "ended", f"a failed read was taken for Ray gone: {status}"
    assert value == 2
