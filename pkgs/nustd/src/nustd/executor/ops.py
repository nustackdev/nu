"""The executor ops: snake_case functions over the interactions, the real API.

Each takes the executor ref first and builds the matching atom, typed by
what it yields. Given a module's ref (``PoolRef()``) it builds that module's
atom (``nustd.mp.Launch``), so ``mp.launch()`` and ``mp.Launch()`` are the
same term. Each executor module's own ``ops`` binds the ref in one line::

    def dispatch(body, worker=None, /, **args):
        return executor.ops.dispatch(PoolRef(), body, worker, **args)

Tagged use goes through the facade (``mp.Executor("gpu").dispatch(...)``), so
no op needs a ``tag`` keyword that could collide with a body lambda's
parameter names.

Given no ref (``ex=None``) an op builds the generic atom, whose bare
``ExecutorRef()`` refuses to build: the executor module's ops are the API.
Status and kill by handle with nothing bound go through the module too
(``nustd.cluster.status(handle)``): its ref names the fabric class whose
``probe`` / ``reap`` answer.

``interrupted()`` and ``until_interrupted()`` read the running task's own
signal and take no executor.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import nu

from .interactions import atom_for


if TYPE_CHECKING:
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


def launch(ex: Nu | None = None, init: Bracket | Nu | None = None) -> nu.Dict:
    """Hand out a worker (cap ``workers``); yields its handle."""
    return nu.Dict(atom_for("Launch", ex)(ex, init))


def workers(ex: Nu | None = None) -> nu.Iterator:
    """Every live worker handle (cap ``workers``)."""
    return nu.Iterator(atom_for("Workers", ex)(ex))


def teleport(ex: Nu | None, body: object, worker: object = None, /, **args: object) -> Nu:
    """Run ``body`` on ``worker`` and yield its value (cap ``workers``). Keeps the body's form."""
    return atom_for("Teleport", ex)(ex, body, worker, **args)


def dispatch(ex: Nu | None, body: object, worker: object = None, /, **args: object) -> nu.Dict:
    """Run ``body`` as a task; yields its task handle."""
    return nu.Dict(atom_for("Dispatch", ex)(ex, body, worker, **args))


def revoke(ex: Nu | None, task: object) -> nu.Bool:
    """Drop a pending task (cap ``revoke``); yields whether it was."""
    return nu.Bool(atom_for("Revoke", ex)(ex, task))


def interrupt(ex: Nu | None, target: object) -> Nu:
    """Set the task's interrupt flag, or every task's on a worker (cap ``interrupt``)."""
    return atom_for("Interrupt", ex)(ex, target)


def cancel(ex: Nu | None, target: object) -> Nu:
    """Raise into the body, or every body on a worker (cap ``cancel``)."""
    return atom_for("Cancel", ex)(ex, target)


def stop(ex: Nu | None, target: object, grace: object = None) -> nu.Object:
    """End gracefully within ``grace`` (cap ``stop``); yields the Status."""
    return nu.Object(atom_for("Stop", ex)(ex, target, grace))


def kill(ex: Nu | None, target: object) -> Nu:
    """End by force, now (cap ``kill``). Nothing bound: the ref's fabric ``reap`` ends a handle of its kind."""
    return atom_for("Kill", ex)(ex, target)


def status(ex: Nu | None, target: object) -> nu.Object:
    """The task's or worker's Status. Nothing bound: the ref's fabric ``probe`` reads a handle of its kind."""
    return nu.Object(atom_for("Status", ex)(ex, target))


def wait(ex: Nu | None, target: object, timeout: object = None) -> nu.Object:
    """Wait until ended, at most ``timeout``; yields the Status."""
    return nu.Object(atom_for("Wait", ex)(ex, target, timeout))


def interrupted() -> nu.Bool:
    """Whether the running task was interrupted. False outside any executor task."""
    return nu.Bool(atom_for("IsInterrupted", None)())


def until_interrupted() -> Nu:
    """Completes once the running task is interrupted; never outside any executor task. A control flow."""
    return atom_for("UntilInterrupted", None)()
