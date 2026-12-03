"""nustd.mp - the pool of worker processes, as one fabric: the reference executor.

**The pool itself is the fabric.** One ``Provide`` at the top of a tree owns
N worker processes, and because the fabric spans many processes it owns the
interactions over them. It implements the ``nustd.executor`` protocol with
every capability (kind ``"mp"``): worker handles (a process) and task
handles (one dispatched body), every verb taking a handle.

- ``pool(...)`` - the preset that stands a pool up: every knob keyword-only
  (``name``, ``init``, ``grace``, ``spares``, ``ready_timeout``,
  ``ack_timeout``), plus ``tags`` and ``body``.
- ``WorkerPool`` - the fabric. Owns ``{id -> process}``, keeps ``spares``
  warm, and on close stops every worker at once under one budget, ``grace``.
  No size, no scheduling: that is policy and belongs to callers.
- ``Executor`` - the facade: ``mp.Executor("gpu").dispatch(body)``.
- the ops, over the untagged pool: ``launch()``, ``workers()``,
  ``teleport()``, ``dispatch()``, ``revoke()``, ``interrupt()``,
  ``cancel()``, ``stop()``, ``kill()``, ``status()``, ``wait()``, and in a
  body ``interrupted()`` / ``until_interrupted()``.
- the atoms: ``Launch`` / ``Workers``; ``Teleport`` / ``Dispatch``;
  ``Revoke`` / ``Interrupt`` / ``Cancel`` / ``Stop`` / ``Kill``;
  ``Status`` / ``Wait``.
- ``PoolRef(tag=)`` - the fabric ref, with the fluent form of every op.
- ``Status`` records (``WorkerStatus`` for a worker), and the errors:
  ``WorkerGone`` (always with a ``cause``), ``ExecutorClosed``,
  ``Cancelled``, ``UnknownHandle``, ``Unsupported``.

Compatibility, for one release: ``PoolClosed`` = ``ExecutorClosed``,
``Interrupted`` = ``Cancelled``, ``UnknownWorker`` = ``UnknownHandle``,
``WorkerStatus`` keeps ``wid`` / ``pid`` / ``pgid`` / ``name`` as properties,
and int worker ids are accepted as targets.

The verbs, in the protocol's words: ``interrupt`` sets a task's
``TaskSignal`` (cooperative, nothing raised); ``cancel`` raises into the
body (an asyncio cancel in the worker, or SIGINT to the group for a worker
or a task that owns its worker); ``stop`` is graceful (the ladder on a
worker: ``stop`` frame, SIGINT 60%, SIGTERM 80%, SIGKILL 95%); ``kill`` is
SIGKILL to the group.

The guarantees: nothing outlives the pool or the host (workers lead their own
process group and watch the parent), Ctrl+C in a terminal reaches only the
host, the event loop never blocks, every pending request gets an answer, and
every worker and task has a status, readable after it is gone.

Every caller value is a child, so a target can come from a ``Ref``, a mem
slot or any query::

    prog = mp.pool(
        name="cells",
        spares=2,
        body=nu.let(lambda w: nu.Sequential(
            mp.dispatch(ticker, w),
            nu.Print(nu.STDOUT, mp.teleport(Ticks.n, w)),
            mp.stop(w),
        ), w=mp.launch()),
    )

``Dispatch`` vs ``Teleport``: ``Dispatch`` returns as soon as the worker
acknowledges receipt and yields a task handle, so it is the verb for
resident, never-terminating trees. ``Teleport`` is request/reply, for work
that finishes. A ``Dispatch`` body is quoted as a ``Literal``: no pass over
the enclosing tree reaches it, so apply what it needs to the body itself.

Only the ``"spawn"`` start method is supported. ``init`` and every body go
through cloudpickle (``nu.lang.wire``), so closures and classes defined
inside a function travel too.
"""

from __future__ import annotations

from nustd.executor.errors import Cancelled, ExecutorClosed, UnknownHandle, Unsupported
from nustd.executor.status import Status as StatusRecord

from . import ops, presets
from .facade import Executor
from .interactions import (
    Cancel,
    Dispatch,
    Interrupt,
    Kill,
    Launch,
    Revoke,
    Status,
    Stop,
    Teleport,
    Wait,
    Workers,
)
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
from .refs import PoolRef
from .resources import (
    Interrupted,
    PoolClosed,
    UnknownWorker,
    WorkerGone,
    WorkerPool,
    WorkerStatus,
)


__all__ = [
    "Cancel",
    "Cancelled",
    "Dispatch",
    "Executor",
    "ExecutorClosed",
    "Interrupt",
    "Interrupted",
    "Kill",
    "Launch",
    "PoolClosed",
    "PoolRef",
    "Revoke",
    "Status",
    "StatusRecord",
    "Stop",
    "Teleport",
    "UnknownHandle",
    "UnknownWorker",
    "Unsupported",
    "Wait",
    "WorkerGone",
    "WorkerPool",
    "WorkerStatus",
    "Workers",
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
