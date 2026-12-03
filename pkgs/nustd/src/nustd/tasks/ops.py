"""The ``nustd.tasks`` ops: the executor ops over the untagged group, ``TaskGroupRef()``.

Each is one line over ``nustd.executor.ops``. The verbs a task group lacks
(``launch``, ``workers``, ``teleport``, ``kill``) are here too, so every
executor module has the same ops; they raise ``Unsupported`` when called.
For a tagged group use the facade, ``tasks.Executor("io").dispatch(...)``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.executor import ops
from nustd.executor.ops import interrupted, until_interrupted

from .refs import TaskGroupRef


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
    """Unsupported: a task group has no workers to hand out."""
    return ops.launch(TaskGroupRef(), init)


def workers() -> nu.Iterator:
    """Unsupported: a task group has no workers to hand out."""
    return ops.workers(TaskGroupRef())


def teleport(body: object, worker: object = None, /, **args: object) -> Nu:
    """Unsupported: a task group has no workers to teleport to."""
    return ops.teleport(TaskGroupRef(), body, worker, **args)


def dispatch(body: object, worker: object = None, /, **args: object) -> nu.Dict:
    """Run ``body`` as a task in the group; yields its handle at once."""
    return ops.dispatch(TaskGroupRef(), body, worker, **args)


def revoke(task: object) -> nu.Bool:
    """Drop a task still waiting for a slot; yields whether it was."""
    return ops.revoke(TaskGroupRef(), task)


def interrupt(target: object) -> Nu:
    """Set the task's interrupt flag."""
    return ops.interrupt(TaskGroupRef(), target)


def cancel(target: object) -> Nu:
    """Raise into the body at its next await."""
    return ops.cancel(TaskGroupRef(), target)


def stop(target: object, grace: object = None) -> nu.Object:
    """Interrupt, cancel at 60% of ``grace``; yields the Status."""
    return ops.stop(TaskGroupRef(), target, grace)


def kill(target: object) -> Nu:
    """Unsupported: a task shares the host's process, so it cannot be ended by force."""
    return ops.kill(TaskGroupRef(), target)


def status(target: object) -> nu.Object:
    """The task's Status."""
    return ops.status(TaskGroupRef(), target)


def wait(target: object, timeout: object = None) -> nu.Object:
    """Wait until ended, at most ``timeout``; yields the Status."""
    return ops.wait(TaskGroupRef(), target, timeout)
