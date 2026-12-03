"""nustd.pool.pools.tasks - asyncio tasks in this process (kind ``"tasks"``).

A pool on the loop it is provided on: its carrier is the asyncio task, made
per run and too cheap to notice; held, it is a resident task with its own
ctx that runs what is sent to it, one at a time. The event loop is the
ground carriers stand on, like the OS for processes.

Implements the ``nustd.pool`` protocol with caps ``revoke``, ``interrupt``,
``cancel`` and ``stop``. No ``kill`` and no isolation: runs share the host's
process and loop, so a body that blocks the loop stalls every run, and a
crash takes the host. Put such bodies on ``mp`` or ``cluster``.

Nesting: a carrier of another pool whose ctx opens ``tasks.pool`` gives the
short runs sent to that carrier a pool of their own::

    c = mp.launch(ctx=tasks.pool(limit=4))
    h = mp.teleport(tasks.dispatch(job), c)    # the inner run's handle
    mp.teleport(tasks.status(h), c)            # later, the same way

Async only (``nu.arun``).
"""

from __future__ import annotations

from nustd.pool.fabric.errors import Cancelled, CarrierGone, PoolClosed, UnknownHandle, Unsupported
from nustd.pool.fabric.records import CarrierStatus, RunStatus

from . import ops, presets
from .fabric import TaskPool
from .facade import Pool
from .interactions import (
    Cancel,
    Carriers,
    Dispatch,
    Interrupt,
    Kill,
    Launch,
    Revoke,
    Status,
    Stop,
    Teleport,
    Wait,
)
from .ops import (
    cancel,
    carriers,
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
)
from .presets import pool
from .refs import TaskPoolRef


__all__ = [
    "Cancel",
    "Cancelled",
    "CarrierGone",
    "CarrierStatus",
    "Carriers",
    "Dispatch",
    "Interrupt",
    "Kill",
    "Launch",
    "Pool",
    "PoolClosed",
    "Revoke",
    "RunStatus",
    "Status",
    "Stop",
    "TaskPool",
    "TaskPoolRef",
    "Teleport",
    "UnknownHandle",
    "Unsupported",
    "Wait",
    "cancel",
    "carriers",
    "dispatch",
    "interrupt",
    "interrupted",
    "kill",
    "launch",
    "ops",
    "pool",
    "presets",
    "revoke",
    "status",
    "stop",
    "teleport",
    "until_interrupted",
    "wait",
]
