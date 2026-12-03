"""nustd.pool.pools.mp - processes on this machine: the reference pool.

**The pool itself is the fabric.** One ``Provide`` at the top of a tree owns
N carrier processes, and because the fabric spans many processes it owns the
interactions over them. It implements the ``nustd.pool`` protocol with every
capability (kind ``"mp"``): carrier handles (a process) and run handles (one
Nu body on one), every verb taking a handle.

- ``pool(...)`` - the preset that stands a pool up: every knob keyword-only
  (``name``, ``ctx``, ``limit``, ``grace``, ``spares``, ``ready_timeout``,
  ``ack_timeout``), plus ``tags`` and ``body``.
- ``ProcessPool`` - the fabric. Owns ``{id -> process}``, keeps ``spares``
  warm, and on close stops every carrier at once under one budget, ``grace``.
- ``Pool`` - the facade: ``mp.Pool("gpu").dispatch(body)``.
- the ops, over the untagged pool: ``launch()``, ``carriers()``,
  ``dispatch()``, ``teleport()``, ``revoke()``, ``interrupt()``,
  ``cancel()``, ``stop()``, ``kill()``, ``status()``, ``wait()``, and in a
  body ``interrupted()`` / ``until_interrupted()``.
- the atoms: ``Launch``, ``Carriers``, ``Dispatch``, ``Teleport``,
  ``Revoke``, ``Interrupt``, ``Cancel``, ``Stop``, ``Kill``, ``Status``,
  ``Wait``.
- ``ProcessPoolRef(tag=)`` - the fabric ref.
- the records ``RunStatus`` and ``CarrierStatus``, and the errors:
  ``CarrierGone`` (always with a ``cause``), ``PoolClosed``,
  ``Cancelled``, ``UnknownHandle``, ``Unsupported``.

A carrier runs one run at a time. A run sent to a held carrier (from
``launch``) while it is busy waits ``pending`` on it, in order; a run with no
carrier gets one of its own from the pool, stopped when it ends, and past
``limit`` of those it waits ``pending`` in the pool queue. Concurrency inside
one process is nesting: hold a carrier whose ``ctx`` opens another pool
(``tasks.pool``) and send it short runs that dispatch into that pool.

The verbs, in the protocol's words: ``interrupt`` sets a run's
``RunSignal`` (cooperative, nothing raised); ``cancel`` raises into the
body (SIGINT to the group of a carrier the pool placed for the run, an
asyncio cancel in a held carrier, which leaves its ctx alone); ``stop`` is graceful (the ladder on a carrier:
``stop`` frame, SIGINT 60%, SIGTERM 80%, SIGKILL 95%); ``kill`` is SIGKILL
to the group.

The guarantees: nothing outlives the pool or the host (carriers lead their
own process group and watch the parent), Ctrl+C in a terminal reaches only
the host, the event loop never blocks, every pending request gets an
answer, and every carrier and run has a status, readable after it is gone.

Every caller value is a child, so a handle can come from a ``Ref``, a mem
slot or any query::

    prog = mp.pool(
        name="cells",
        ctx=nu.let(Ticks, None),
        limit=4,
        body=nu.let(lambda c: nu.Sequential(
            mp.teleport(tick, c),
            nu.Print(nu.STDOUT, mp.teleport(Ticks.n, c)),  # the same Ticks frame
            mp.stop(c),
        ), c=mp.launch()),
    )

``Dispatch`` vs ``Teleport``: ``Dispatch`` returns as soon as the carrier
acknowledges receipt and yields a run handle. ``Teleport`` is
request/reply, for work that finishes. A ``Dispatch`` body is quoted as a
``Literal``: no pass over the enclosing tree reaches it, so apply what it
needs to the body itself.

Only the ``"spawn"`` start method is supported. ``ctx`` and every body go
through cloudpickle (``nu.lang.wire``), so closures and classes defined
inside a function travel too.
"""

from __future__ import annotations

from nustd.pool.fabric.errors import Cancelled, CarrierGone, PoolClosed, UnknownHandle, Unsupported
from nustd.pool.fabric.records import CarrierStatus, RunStatus

from . import ops, presets
from .fabric import ProcessPool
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
from .refs import ProcessPoolRef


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
    "ProcessPool",
    "ProcessPoolRef",
    "Revoke",
    "RunStatus",
    "Status",
    "Stop",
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
