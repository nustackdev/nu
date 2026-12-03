"""nustd.pool.pools.threads - threads in this process (kind ``"threads"``).

Carriers are threads; each runs one run at a time with the sync runner.
``dispatch`` queues a body and hands back a run handle at once. A run the
pool places itself gets a carrier of its own on a pool thread, up to
``limit`` at once; past it, runs wait in the pool queue. ``launch`` holds a
carrier: a dedicated thread that enters its ``ctx`` once and runs what is
sent to it in order; runs sent while it is busy wait on it. Implements the
``nustd.pool`` protocol with caps ``revoke``, ``interrupt``, ``stop`` and
``sync``:

- ``revoke``: a pending run (in either queue) never starts.
- ``interrupt``: sets the run's flag; the body polls ``interrupted()`` or
  blocks in ``until_interrupted()``.
- ``stop``: cooperative. A run is interrupted and waited for ``grace``;
  one still going is returned still ``stopping`` and stays so until its body
  ends (a thread has nothing to escalate to). A held carrier takes no more
  runs, revokes its queue, stops its run that way and tears its ctx down
  once that run is over.
- no ``cancel`` or ``kill``: Python cannot safely raise into another
  thread, and a thread cannot be killed. They raise ``Unsupported``.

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

from nustd.pool.fabric import (
    Cancelled,
    CarrierGone,
    CarrierStatus,
    PoolClosed,
    RunStatus,
    UnknownHandle,
    Unsupported,
)

from . import ops, presets
from .fabric import ThreadPool
from .facade import Pool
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
    "Cancelled",
    "CarrierGone",
    "CarrierStatus",
    "Pool",
    "PoolClosed",
    "RunStatus",
    "ThreadPool",
    "ThreadPoolRef",
    "UnknownHandle",
    "Unsupported",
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
