"""nustd.threads - the thread executor (kind ``"threads"``).

A pool of daemon threads in this process. ``dispatch`` queues a body and
hands back a task handle at once; a free thread runs it with the sync
runner. Implements the ``nustd.executor`` protocol with caps ``revoke``,
``interrupt`` and ``sync``:

- ``revoke``: a task still queued (past ``max_workers``) never starts.
- ``interrupt``: sets the task's flag; the body polls ``interrupted()`` or
  blocks in ``until_interrupted()``.
- no ``cancel``, ``stop`` or ``kill``: Python cannot safely raise into
  another thread, and a thread cannot be killed. They raise
  ``Unsupported``.

Async-only bodies are refused at dispatch. Leaving the bracket revokes the
queue, interrupts running tasks, waits ``grace``, then abandons what is
left as daemon threads, recorded ``lost``. Works under ``nu.run`` and
``nu.arun``; every verb is non-blocking.

    POOL = threads.Executor()
    nu.run(threads.pool(max_workers=2, body=nu.let(
        lambda h: POOL.wait(h, 10), h=POOL.dispatch(work()))))
"""

from __future__ import annotations

from nustd.executor.errors import ExecutorClosed, UnknownHandle, Unsupported
from nustd.executor.status import Status as StatusRecord

from . import ops, presets
from .fabric import ThreadPool
from .facade import Executor
from .interactions import Dispatch, Interrupt, Revoke, Status, Wait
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
from .presets import pool
from .refs import ThreadPoolRef


__all__ = [
    "Dispatch",
    "Executor",
    "ExecutorClosed",
    "Interrupt",
    "Revoke",
    "Status",
    "StatusRecord",
    "ThreadPool",
    "ThreadPoolRef",
    "UnknownHandle",
    "Unsupported",
    "Wait",
    "cancel",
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
    "workers",
]
