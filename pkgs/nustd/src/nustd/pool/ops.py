"""The pool ops: snake_case functions over the interactions, typed by what they yield.

Each takes the pool's ref first, explicitly, and builds the atom over it::

    ops.dispatch(MyPoolRef("gpu"), body)

A pool module's facade holds its ref and calls these, and its module ops
are that facade with no tag (``<module>.launch(...)`` is
``<module>.Pool().launch(...)``), so tagged use reads
``<module>.Pool("gpu").dispatch(...)`` and no op needs a ``tag`` keyword
that could collide with a body lambda's parameter names.

``interrupted()`` and ``until_interrupted()`` read the running run's own
signal and take no pool.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu
from nu.lang.sentinels import UNSET, Unset

from .interactions import (
    Cancel,
    Carriers,
    Dispatch,
    Interrupt,
    IsInterrupted,
    Kill,
    Launch,
    Revoke,
    Status,
    Stop,
    Teleport,
    UntilInterrupted,
    Wait,
)


if TYPE_CHECKING:
    from nu.lang import Bracket, FloatArg, NoneArg, Nu

    from .interactions import HandleArg


__all__ = [
    "cancel",
    "carriers",
    "dispatch",
    "interrupt",
    "interrupted",
    "kill",
    "launch",
    "revoke",
    "status",
    "stop",
    "teleport",
    "until_interrupted",
    "wait",
]


def launch(pool: Nu, ctx: Bracket | Nu | Unset = UNSET) -> nu.Dict:
    """Provision a carrier and hold it; yields its carrier handle.

    ``ctx`` overrides the pool's: a bracket written here is quoted, any other
    term yields the bracket when the launch runs.
    """
    return nu.Dict(Launch(pool, ctx))


def carriers(pool: Nu) -> nu.Iterator:
    """The live held carrier handles."""
    return nu.Iterator(Carriers(pool))


def teleport(pool: Nu, body: object, carrier: HandleArg | NoneArg = None, /, **args: object) -> Nu:
    """Start a run of ``body`` (on ``carrier`` when given) and yield its value. Keeps the body's form."""
    return Teleport(pool, body, carrier, **args)


def dispatch(
    pool: Nu, body: object, carrier: HandleArg | NoneArg = None, /, **args: object
) -> nu.Dict:
    """Start a run of ``body`` (on ``carrier`` when given); yields its run handle."""
    return nu.Dict(Dispatch(pool, body, carrier, **args))


def revoke(pool: Nu, run: HandleArg) -> nu.Bool:
    """Drop a pending run (cap ``revoke``); yields whether it was."""
    return nu.Bool(Revoke(pool, run))


def interrupt(pool: Nu, run: HandleArg) -> Nu:
    """Set the run's interrupt flag (cap ``interrupt``); the body decides."""
    return Interrupt(pool, run)


def cancel(pool: Nu, run: HandleArg) -> Nu:
    """Raise into the run's body (cap ``cancel``)."""
    return Cancel(pool, run)


def stop(pool: Nu, target: HandleArg, grace: FloatArg | NoneArg = None) -> nu.Object:
    """End a run or a carrier gracefully within ``grace`` (cap ``stop``); yields its status."""
    return nu.Object(Stop(pool, target, grace))


def kill(pool: Nu, target: HandleArg) -> Nu:
    """End a carrier (a run's carrier) by force, now (cap ``kill``). Nothing bound: ``reap`` by handle."""
    return Kill(pool, target)


def status(pool: Nu, target: HandleArg) -> nu.Object:
    """The run's or carrier's status. Nothing bound: the ref's fabric ``probe`` reads a handle of its kind."""
    return nu.Object(Status(pool, target))


def wait(pool: Nu, target: HandleArg, timeout: FloatArg | NoneArg = None) -> nu.Object:
    """Wait until the run or carrier ended, at most ``timeout``; yields its status."""
    return nu.Object(Wait(pool, target, timeout))


def interrupted() -> nu.Bool:
    """Whether the running run was interrupted. False outside any run."""
    return nu.Bool(IsInterrupted())


def until_interrupted() -> Nu:
    """Completes once the running run is interrupted; never outside any run. A control flow."""
    return UntilInterrupted()
