"""The ``nustd.threads`` ops: the executor ops over the untagged pool, ``ThreadPoolRef()``.

Each is one line over ``nustd.executor.ops``. The verbs a thread pool lacks
(``launch``, ``workers``, ``teleport``, ``cancel``, ``stop``, ``kill``) are
here too, so every executor module has the same ops; they raise
``Unsupported`` when called. For a tagged pool use the facade,
``threads.Executor("io").dispatch(...)``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.executor import ops
from nustd.executor.ops import interrupted, until_interrupted

from .refs import ThreadPoolRef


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
    """Unsupported: a thread pool has no workers to hand out."""
    return ops.launch(ThreadPoolRef(), init)


def workers() -> nu.Iterator:
    """Unsupported: a thread pool has no workers to hand out."""
    return ops.workers(ThreadPoolRef())


def teleport(body: object, worker: object = None, /, **args: object) -> Nu:
    """Unsupported: a thread pool has no workers to teleport to."""
    return ops.teleport(ThreadPoolRef(), body, worker, **args)


def dispatch(body: object, worker: object = None, /, **args: object) -> nu.Dict:
    """Queue ``body`` as a task on a pool thread; yields its handle at once."""
    return ops.dispatch(ThreadPoolRef(), body, worker, **args)


def revoke(task: object) -> nu.Bool:
    """Take a queued task back; yields whether it was still queued."""
    return ops.revoke(ThreadPoolRef(), task)


def interrupt(target: object) -> Nu:
    """Set the task's interrupt flag."""
    return ops.interrupt(ThreadPoolRef(), target)


def cancel(target: object) -> Nu:
    """Unsupported: Python cannot safely raise into another thread."""
    return ops.cancel(ThreadPoolRef(), target)


def stop(target: object, grace: object = None) -> nu.Object:
    """Unsupported: a thread cannot be made to stop; interrupt it."""
    return ops.stop(ThreadPoolRef(), target, grace)


def kill(target: object) -> Nu:
    """Unsupported: a thread cannot be killed."""
    return ops.kill(ThreadPoolRef(), target)


def status(target: object) -> nu.Object:
    """The task's Status."""
    return ops.status(ThreadPoolRef(), target)


def wait(target: object, timeout: object = None) -> nu.Object:
    """Wait until ended, at most ``timeout``; yields the Status."""
    return ops.wait(ThreadPoolRef(), target, timeout)
