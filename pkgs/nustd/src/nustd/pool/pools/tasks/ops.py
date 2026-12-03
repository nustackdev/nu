"""The ``nustd.pool.pools.tasks`` ops: the pool ops over the untagged pool, ``TaskPoolRef()``.

Each is one line over ``nustd.pool.ops``. For a tagged pool use the facade,
``tasks.Pool("gpu").dispatch(...)``. A verb this pool lacks raises
``Unsupported`` when the op is called.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.pool import ops
from nustd.pool.ops import interrupted, until_interrupted

from .refs import TaskPoolRef


if TYPE_CHECKING:
    import nu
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


def launch(ctx: Bracket | Nu | None = None) -> nu.Dict:
    """Provision a carrier and hold it; yields its carrier handle. ``ctx`` overrides the pool's."""
    return ops.launch(TaskPoolRef(), ctx)


def carriers() -> nu.Iterator:
    """The live carrier handles."""
    return ops.carriers(TaskPoolRef())


def dispatch(body: object, carrier: object = None, /, **args: object) -> nu.Dict:
    """Start a run of ``body`` (on ``carrier`` when given); yields its run handle."""
    return ops.dispatch(TaskPoolRef(), body, carrier, **args)


def teleport(body: object, carrier: object = None, /, **args: object) -> Nu:
    """Start a run of ``body`` (on ``carrier`` when given) and yield its value."""
    return ops.teleport(TaskPoolRef(), body, carrier, **args)


def revoke(run: object) -> nu.Bool:
    """Drop a pending run; yields whether it was."""
    return ops.revoke(TaskPoolRef(), run)


def interrupt(run: object) -> Nu:
    """Set the run's interrupt flag; the body decides."""
    return ops.interrupt(TaskPoolRef(), run)


def cancel(run: object) -> Nu:
    """Raise into the run's body."""
    return ops.cancel(TaskPoolRef(), run)


def stop(target: object, grace: object = None) -> nu.Object:
    """End a run or a carrier gracefully within ``grace``; yields its status."""
    return ops.stop(TaskPoolRef(), target, grace)


def kill(target: object) -> Nu:
    """End a carrier (a run's carrier) by force, now. Nothing bound: ``reap`` by handle."""
    return ops.kill(TaskPoolRef(), target)


def status(target: object) -> nu.Object:
    """The run's or carrier's status. Nothing bound: ``probe`` by handle."""
    return ops.status(TaskPoolRef(), target)


def wait(target: object, timeout: object = None) -> nu.Object:
    """Wait until the run or carrier ended, at most ``timeout``; yields its status."""
    return ops.wait(TaskPoolRef(), target, timeout)
