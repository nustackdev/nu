"""The ``nustd.tasks`` ops: the executor ops over the untagged group, ``TaskGroupRef()``.

Each is one line over ``nustd.executor.ops``. For a tagged group use the
facade, ``tasks.Executor("io").dispatch(...)``. ``launch``, ``workers``,
``teleport`` and ``kill`` are absent: the group has no workers and no forced
end (the facade has them, and they raise ``Unsupported``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..executor import ops
from ..executor.ops import interrupted, until_interrupted
from .refs import TaskGroupRef


if TYPE_CHECKING:
    import nu
    from nu.lang import Nu


__all__ = [
    "cancel",
    "dispatch",
    "interrupt",
    "interrupted",
    "revoke",
    "status",
    "stop",
    "until_interrupted",
    "wait",
]


def dispatch(body: object, /, **args: object) -> nu.Dict:
    """Run ``body`` as a task in the group; yields its handle at once."""
    return ops.dispatch(TaskGroupRef(), body, None, **args)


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


def status(target: object) -> nu.Object:
    """The task's Status."""
    return ops.status(TaskGroupRef(), target)


def wait(target: object, timeout: object = None) -> nu.Object:
    """Wait until ended, at most ``timeout``; yields the Status."""
    return ops.wait(TaskGroupRef(), target, timeout)
