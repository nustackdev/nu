"""nustd.pool.pools.threads - threads in this process (kind ``"threads"``).

A pool of daemon threads. ``dispatch`` queues a body and hands back a run
handle at once; a free thread runs it with the sync runner. Implements the
``nustd.pool`` protocol with caps ``revoke``, ``interrupt`` and ``sync``:

- ``revoke``: a run still queued (past ``limit``) never starts.
- ``interrupt``: sets the run's flag; the body polls ``interrupted()`` or
  blocks in ``until_interrupted()``.
- no ``cancel``, ``stop`` or ``kill``: Python cannot safely raise into
  another thread, and a thread cannot be killed. They raise
  ``Unsupported``.

Held thread carriers serve what is not thread-safe or keeps a session (a
sqlite connection, a GPU context, a blocking client). Async-only bodies are
refused at dispatch. Leaving the bracket revokes the queue, interrupts
running runs, waits ``grace``, then abandons what is left as daemon
threads, recorded ``lost``. Works under ``nu.run`` and ``nu.arun``; every
verb is non-blocking::

    nu.run(threads.pool(limit=2, body=nu.let(
        lambda h: threads.wait(h, 10), h=threads.dispatch(work()))))
"""

from __future__ import annotations

from nustd.pool.errors import Cancelled, CarrierGone, PoolClosed, UnknownHandle, Unsupported
from nustd.pool.records import CarrierStatus, RunStatus

from . import ops, presets
from .fabric import ThreadPool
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
from .refs import ThreadPoolRef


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
    "Teleport",
    "ThreadPool",
    "ThreadPoolRef",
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
