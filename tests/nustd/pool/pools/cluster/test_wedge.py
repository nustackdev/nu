"""The cluster pool on a real Ray (tier A): a run that fails off the paths the pool expects.

A teleport or a dispatch can fail outside its body: a term that cannot be
pickled here or loaded on the actor, a value or an error that cannot come
back. Each must end its run failed with an error the caller can read, and
leave its carrier (or its ``limit`` slot) free: the test asks the same pool
for one more run, which a carrier left busy or a slot never given back
would never start.
"""

from __future__ import annotations

import os
import threading
from typing import TYPE_CHECKING

import pytest
from _support.pool_cases.case_cluster import ensure_ray

import nu
from nustd.pool.pools import cluster
from nustd.pool.pools.cluster import Cancelled


if TYPE_CHECKING:
    from collections.abc import Callable


pytestmark = [pytest.mark.ray, pytest.mark.timeout(120)]


@pytest.fixture(autouse=True)
def _ray() -> None:
    ok, why = ensure_ray()
    if not ok:
        pytest.skip(why)


facade = cluster.Pool()

WEDGED = "wedged"


def keeper() -> tuple[list, Callable]:
    """A list and a host action that appends what it is given to it."""
    seen: list = []

    @nu.host(base=nu.lang.ScalarAction, mutates=frozenset({0}))
    def keep(value: object) -> None:
        seen.append(value)

    return seen, keep


@nu.host(base=nu.lang.ScalarQuery)
def error_of(err: object) -> object:
    """The exception a caught error carries."""
    return getattr(err, "exception", err)


async def arun(body: nu.Nu, **knobs: object) -> None:
    await nu.arun(cluster.pool(name="wedge", grace=2.0, body=body, **knobs))  # type: ignore[arg-type]


def caught(term: nu.Nu) -> nu.Nu:
    """``term``'s value, or the exception it raised."""
    return nu.TryCatch(term, catch=lambda err: error_of(err))


def in_time(term: nu.Nu, seconds: float = 20.0) -> nu.Nu:
    """``term``'s value, or ``WEDGED`` when it did not come within ``seconds``."""
    return nu.Timeout(seconds, term, on_timeout=WEDGED)


# --- bodies (host callables cross by value) ------------------------------------------


@nu.host(base=nu.lang.ScalarQuery)
def a_lock() -> object:
    """A value no pickle carries back."""
    import threading

    return threading.Lock()


class _LoadsOnceError(Exception):
    """An error that loads once (on the actor, where it is checked) and never again.

    The stand-in for an error class the actor can import and the driver cannot.
    """

    def __init__(self, path: str) -> None:
        super().__init__(path)
        self.path = path

    def __reduce__(self) -> tuple:
        return os.mkdir, (self.path,)


@nu.host(base=nu.lang.ScalarQuery)
def own_cancel() -> object:
    """Raises a cancel nobody asked for, as awaiting a cancelled future does."""
    import asyncio

    raise asyncio.CancelledError


@nu.host(base=nu.lang.ScalarQuery)
def raise_loads_once(path: str) -> object:
    raise _LoadsOnceError(path)


class _NeverLoads:
    """A value that pickles and fails to load anywhere."""

    def __reduce__(self) -> tuple:
        return int, ("not a number",)


def unloadable_term() -> nu.Nu:
    """A term that pickles here and cannot be loaded on the actor."""
    bad = _NeverLoads()

    @nu.host(base=nu.lang.ScalarQuery)
    def reads_bad() -> object:
        return bad is not None

    return reads_bad()


def unpicklable_term() -> nu.Nu:
    """A term that cannot be pickled at all."""
    lock = threading.Lock()

    @nu.host(base=nu.lang.ScalarQuery)
    def reads_lock() -> object:
        return lock.locked()

    return reads_lock()


# --- a teleport -----------------------------------------------------------------------


def teleported_then(body: Callable[[], nu.Nu], keep: Callable) -> nu.Nu:
    """On a held carrier: teleport ``body()`` (its error kept), the carrier's status, one more teleport."""
    return nu.let(
        lambda w: nu.Sequential(
            keep(caught(facade.teleport(body(), w))),
            keep(facade.status(w)),
            keep(in_time(facade.teleport(nu.Add(1, 1), w))),
        ),
        w=facade.launch(),
    )


TELEPORTS = {
    "value_cannot_cross": (lambda _: a_lock(), RuntimeError, "not sendable"),
    "term_cannot_be_pickled": (lambda _: unpicklable_term(), TypeError, "lock"),
    "term_cannot_load_there": (lambda _: unloadable_term(), ValueError, "not a number"),
    "error_cannot_load_here": (raise_loads_once, RuntimeError, "cannot be loaded here"),
    "body_raises_its_own_cancel": (lambda _: own_cancel(), Cancelled, "cancelled"),
}


@pytest.mark.parametrize("case", list(TELEPORTS))
async def test_a_teleport_that_fails_outside_its_body_raises_and_leaves_its_carrier_free(
    case, tmp_path
):
    make, kind, says = TELEPORTS[case]
    seen, keep = keeper()
    path = str(tmp_path / "once")
    await arun(teleported_then(lambda: make(path), keep))
    error, carrier, again = seen
    assert isinstance(error, kind), f"{type(error).__name__}: {error}"
    assert says in str(error), error
    assert carrier.run is None, f"the carrier still holds the failed run: {carrier}"
    if kind is not Cancelled:
        assert carrier.errors, f"the failed run's error is not on its carrier: {carrier}"
    assert again == 2, f"the next teleport never ran ({again})"


async def test_a_placed_teleport_that_fails_outside_its_body_gives_its_slot_back():
    seen, keep = keeper()
    await arun(
        nu.Sequential(
            keep(caught(facade.teleport(a_lock()))),
            keep(in_time(facade.teleport(nu.Add(1, 1)))),
        ),
        limit=1,
    )
    error, again = seen
    assert isinstance(error, RuntimeError), f"{type(error).__name__}: {error}"
    assert "not sendable" in str(error), error
    assert again == 2, f"the pool's one slot never came back ({again})"


# --- a dispatch -------------------------------------------------------------------------


async def test_a_dispatch_whose_error_cannot_load_here_ends_failed_and_leaves_its_carrier_free(
    tmp_path,
):
    seen, keep = keeper()
    path = str(tmp_path / "once")
    await arun(
        nu.let(
            lambda w: nu.Sequential(
                keep(
                    nu.let(
                        lambda h: facade.wait(h, 20), h=facade.dispatch(raise_loads_once(path), w)
                    )
                ),
                keep(facade.status(w)),
                keep(in_time(facade.teleport(nu.Add(1, 1), w))),
            ),
            w=facade.launch(),
        )
    )
    run, carrier, again = seen
    assert run.state == "ended", f"the failed run still reads {run.state}: {run}"
    assert run.exit == "failed", run
    assert "cannot be loaded here" in str(run.error), run
    assert carrier.run is None, carrier
    assert again == 2, again
