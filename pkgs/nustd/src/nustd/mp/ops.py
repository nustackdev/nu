"""The ``nustd.mp`` ops: the executor ops over the untagged pool, ``PoolRef()``.

Each is one line over ``nustd.executor.ops``. For a tagged pool use the
facade, ``mp.Executor("gpu").dispatch(...)``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.executor import ops
from nustd.executor.ops import interrupted, until_interrupted

from .refs import PoolRef


if TYPE_CHECKING:
    import nu
    from nu.lang import Bracket, Nu


__all__ = [
    "cancel",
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
    "workers",
]


def launch(init: Bracket | Nu | None = None) -> nu.Dict:
    """Hand out a worker; yields its handle."""
    return ops.launch(PoolRef(), init)


def workers() -> nu.Iterator:
    """Every live worker handle."""
    return ops.workers(PoolRef())


def teleport(body: object, worker: object = None, /, **args: object) -> Nu:
    """Run ``body`` on ``worker`` and yield its value."""
    return ops.teleport(PoolRef(), body, worker, **args)


def dispatch(body: object, worker: object = None, /, **args: object) -> nu.Dict:
    """Run ``body`` as a task (on a worker of its own when ``worker`` is None); yields its handle."""
    return ops.dispatch(PoolRef(), body, worker, **args)


def revoke(task: object) -> nu.Bool:
    """Drop a pending task; yields whether it was."""
    return ops.revoke(PoolRef(), task)


def interrupt(target: object) -> Nu:
    """Set the task's interrupt flag (every task's on a worker)."""
    return ops.interrupt(PoolRef(), target)


def cancel(target: object) -> Nu:
    """Raise into the body; SIGINT on a worker."""
    return ops.cancel(PoolRef(), target)


def stop(target: object, grace: object = None) -> nu.Object:
    """End gracefully within ``grace``; yields the Status."""
    return ops.stop(PoolRef(), target, grace)


def kill(target: object) -> Nu:
    """SIGKILL the worker's group."""
    return ops.kill(PoolRef(), target)


def status(target: object) -> nu.Object:
    """The task's or worker's Status."""
    return ops.status(PoolRef(), target)


def wait(target: object, timeout: object = None) -> nu.Object:
    """Wait until ended, at most ``timeout``; yields the Status."""
    return ops.wait(PoolRef(), target, timeout)
