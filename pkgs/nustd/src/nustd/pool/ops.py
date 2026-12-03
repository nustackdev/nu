"""The pool ops: snake_case functions over the interactions, the real API.

Each takes the pool ref first and builds the matching atom, typed by what it
yields. Given a module's ref (``ProcessPoolRef()``) it builds that module's
atom (``nustd.pool.pools.mp.Launch``), so ``mp.launch()`` and ``mp.Launch()``
are the same term. Each pool module's own ``ops`` binds the ref in one line::

    def dispatch(body, carrier=None, /, **args):
        return pool.ops.dispatch(ProcessPoolRef(), body, carrier, **args)

Tagged use goes through the facade (``mp.Pool("gpu").dispatch(...)``), so no
op needs a ``tag`` keyword that could collide with a body lambda's parameter
names.

Given no ref (``ex=None``) an op builds the generic atom, whose bare
``PoolRef()`` refuses to build: the pool module's ops are the API. Status
and kill by handle with nothing bound go through the module too
(``nustd.pool.pools.cluster.status(handle)``): its ref names the fabric
class whose ``probe`` / ``reap`` answer.

``interrupted()`` and ``until_interrupted()`` read the running run's own
signal and take no pool.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu

from .interactions import atom_for


if TYPE_CHECKING:
    from nu.lang import Bracket, Nu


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


def launch(ex: Nu | None = None, ctx: Bracket | Nu | None = None) -> nu.Dict:
    """Provision a carrier and hold it; yields its carrier handle. ``ctx`` overrides the pool's."""
    return nu.Dict(atom_for("Launch", ex)(ex, ctx))


def carriers(ex: Nu | None = None) -> nu.Iterator:
    """The live carrier handles."""
    return nu.Iterator(atom_for("Carriers", ex)(ex))


def teleport(ex: Nu | None, body: object, carrier: object = None, /, **args: object) -> Nu:
    """Start a run of ``body`` (on ``carrier`` when given) and yield its value. Keeps the body's form."""
    return atom_for("Teleport", ex)(ex, body, carrier, **args)


def dispatch(ex: Nu | None, body: object, carrier: object = None, /, **args: object) -> nu.Dict:
    """Start a run of ``body`` (on ``carrier`` when given); yields its run handle."""
    return nu.Dict(atom_for("Dispatch", ex)(ex, body, carrier, **args))


def revoke(ex: Nu | None, run: object) -> nu.Bool:
    """Drop a pending run (cap ``revoke``); yields whether it was."""
    return nu.Bool(atom_for("Revoke", ex)(ex, run))


def interrupt(ex: Nu | None, run: object) -> Nu:
    """Set the run's interrupt flag (cap ``interrupt``); the body decides."""
    return atom_for("Interrupt", ex)(ex, run)


def cancel(ex: Nu | None, run: object) -> Nu:
    """Raise into the run's body (cap ``cancel``)."""
    return atom_for("Cancel", ex)(ex, run)


def stop(ex: Nu | None, target: object, grace: object = None) -> nu.Object:
    """End a run or a carrier gracefully within ``grace`` (cap ``stop``); yields its status."""
    return nu.Object(atom_for("Stop", ex)(ex, target, grace))


def kill(ex: Nu | None, target: object) -> Nu:
    """End a carrier (a run's carrier) by force, now (cap ``kill``). Nothing bound: ``reap`` by handle."""
    return atom_for("Kill", ex)(ex, target)


def status(ex: Nu | None, target: object) -> nu.Object:
    """The run's or carrier's status. Nothing bound: the ref's fabric ``probe`` reads a handle of its kind."""
    return nu.Object(atom_for("Status", ex)(ex, target))


def wait(ex: Nu | None, target: object, timeout: object = None) -> nu.Object:
    """Wait until the run or carrier ended, at most ``timeout``; yields its status."""
    return nu.Object(atom_for("Wait", ex)(ex, target, timeout))


def interrupted() -> nu.Bool:
    """Whether the running run was interrupted. False outside any run."""
    return nu.Bool(atom_for("IsInterrupted", None)())


def until_interrupted() -> Nu:
    """Completes once the running run is interrupted; never outside any run. A control flow."""
    return atom_for("UntilInterrupted", None)()
