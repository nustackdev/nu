"""nustd.pool.pools.threads - threads in this process (kind ``"threads"``).

Carriers are threads; each runs one run at a time with the sync runner.
``dispatch`` queues a body and hands back a run handle at once. A run the
pool places itself gets a carrier of its own on a pool thread, up to
``limit`` at once; past it, runs wait in the pool queue. ``launch`` holds a
carrier: a dedicated thread that enters its ``ctx`` once and runs what is
sent to it in order; runs sent while it is busy wait on it. Implements the
``nustd.pool`` protocol with caps ``revoke``, ``interrupt`` and ``sync``:

- ``revoke``: a pending run (in either queue) never starts.
- ``interrupt``: sets the run's flag; the body polls ``interrupted()`` or
  blocks in ``until_interrupted()``.
- no ``cancel``, ``stop`` or ``kill``: Python cannot safely raise into
  another thread, and a thread cannot be killed. They raise
  ``Unsupported``; a held carrier ends when the pool closes.

Held thread carriers serve what is not thread-safe or keeps a session (a
sqlite connection, a GPU context, a blocking client): the ctx is private to
that thread. Async-only bodies are refused at dispatch. Leaving the bracket
revokes both queues, interrupts running runs, waits ``grace`` for carriers
to end and tear down their ctx, then abandons what is left as daemon
threads, recorded ``lost``. Works under ``nu.run`` and ``nu.arun``::

    nu.run(threads.pool(limit=2, body=nu.let(
        lambda h: threads.wait(h, 10), h=threads.dispatch(work()))))

    nu.run(threads.pool(body=nu.let(
        lambda c: threads.teleport(query(), c),
        c=threads.launch(nu.Provide(Sqlite, kwargs={"path": "app.db"})))))
"""

from __future__ import annotations

from nustd.pool.fabric.errors import Cancelled, CarrierGone, PoolClosed, UnknownHandle, Unsupported
from nustd.pool.fabric.records import CarrierStatus, RunStatus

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
