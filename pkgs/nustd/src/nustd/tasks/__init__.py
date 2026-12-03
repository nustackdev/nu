"""nustd.tasks - the managed asyncio task executor, in this process (kind ``"tasks"``).

A task group on the loop it is provided on: ``dispatch`` runs a body as one
asyncio task and hands back a task handle at once. It implements the
``nustd.executor`` protocol with caps ``revoke``, ``interrupt``, ``cancel``
and ``stop``. No ``kill`` and no workers: tasks share the host's process and
loop, so a body that blocks the loop stalls every task, and a crash takes
the host. Put such bodies on ``nustd.mp`` or ``nustd.cluster``.

- ``group(...)`` - the preset: ``name``, ``limit``, ``grace``, ``init``,
  ``strict``, plus ``tags`` and ``body``.
- ``TaskGroup`` - the fabric.
- ``Executor`` - the facade: ``tasks.Executor("io").dispatch(body)``.
- the ops, over the untagged group: ``dispatch()``, ``revoke()``,
  ``interrupt()``, ``cancel()``, ``stop()``, ``status()``, ``wait()``, and
  in a body ``interrupted()`` / ``until_interrupted()``. ``launch()``,
  ``workers()``, ``teleport()`` and ``kill()`` exist too and raise
  ``Unsupported``, as on every executor module.
- the atoms: ``Dispatch``, ``Revoke``, ``Interrupt``, ``Cancel``, ``Stop``,
  ``Status``, ``Wait``.
- ``TaskGroupRef(tag=)`` - the fabric ref.

What a task sees: the provide-site Context plus ``init``, its shipped args
and its own ``TaskSignal``; never the dispatcher's Context. Under an mp
worker, ``mp.pool(init=tasks.group(limit=8))`` gives every body sent to that
worker the group, and ``teleport(tasks.group(body=...), w)`` a group that
lives as long as that body::

    prog = tasks.group(
        name="cells",
        limit=8,
        body=nu.let(
            lambda h: nu.Sequential(nu.Delay(1), tasks.stop(h)),
            h=tasks.dispatch(child),
        ),
    )
"""

from __future__ import annotations

from nustd.executor.errors import ExecutorClosed, UnknownHandle, Unsupported
from nustd.executor.status import Status as StatusRecord

from . import ops, presets
from .fabric import TaskGroup
from .facade import Executor
from .interactions import Cancel, Dispatch, Interrupt, Revoke, Status, Stop, Wait
from .ops import (
    cancel,
    dispatch,
    interrupt,
    interrupted,
    kill,
    launch,
    revoke,
    status,
    stop,
    teleport,
    until_interrupted,
    wait,
    workers,
)
from .presets import group
from .refs import TaskGroupRef


__all__ = [
    "Cancel",
    "Dispatch",
    "Executor",
    "ExecutorClosed",
    "Interrupt",
    "Revoke",
    "Status",
    "StatusRecord",
    "Stop",
    "TaskGroup",
    "TaskGroupRef",
    "UnknownHandle",
    "Unsupported",
    "Wait",
    "cancel",
    "dispatch",
    "group",
    "interrupt",
    "interrupted",
    "kill",
    "launch",
    "ops",
    "presets",
    "revoke",
    "status",
    "stop",
    "teleport",
    "until_interrupted",
    "wait",
    "workers",
]
