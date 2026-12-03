"""The ``nustd.cluster`` ops: the executor ops over the untagged actor pool, ``ActorPoolRef()``.

Each is one line over ``nustd.executor.ops``. For a tagged pool use the
facade, ``cluster.Executor("gpu").dispatch(...)``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.executor import ops
from nustd.executor.ops import interrupted, until_interrupted

from .refs import ActorPoolRef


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
    return ops.launch(ActorPoolRef(), init)


def workers() -> nu.Iterator:
    """Every live worker handle."""
    return ops.workers(ActorPoolRef())


def teleport(body: object, worker: object = None, /, **args: object) -> Nu:
    """Run ``body`` on ``worker`` and yield its value."""
    return ops.teleport(ActorPoolRef(), body, worker, **args)


def dispatch(body: object, worker: object = None, /, **args: object) -> nu.Dict:
    """Run ``body`` as a task (on a worker of its own when ``worker`` is None); yields its handle."""
    return ops.dispatch(ActorPoolRef(), body, worker, **args)


def revoke(task: object) -> nu.Bool:
    """Drop a pending task; yields whether it was."""
    return ops.revoke(ActorPoolRef(), task)


def interrupt(target: object) -> Nu:
    """Set the task's interrupt flag (every task's on a worker)."""
    return ops.interrupt(ActorPoolRef(), target)


def cancel(target: object) -> Nu:
    """Cancel the body at its next await (every body on a worker)."""
    return ops.cancel(ActorPoolRef(), target)


def stop(target: object, grace: object = None) -> nu.Object:
    """End gracefully within ``grace``; yields the Status."""
    return ops.stop(ActorPoolRef(), target, grace)


def kill(target: object) -> Nu:
    """``ray.kill`` the worker (a task's worker)."""
    return ops.kill(ActorPoolRef(), target)


def status(target: object) -> nu.Object:
    """The task's or worker's Status."""
    return ops.status(ActorPoolRef(), target)


def wait(target: object, timeout: object = None) -> nu.Object:
    """Wait until ended, at most ``timeout``; yields the Status."""
    return ops.wait(ActorPoolRef(), target, timeout)
