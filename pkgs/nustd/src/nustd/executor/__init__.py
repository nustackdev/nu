"""nustd.executor - the executor protocol: one interface over every place a body can run.

An executor runs bodies somewhere and hands out handles for them. Four
implement this protocol:

- ``nustd.mp``: worker processes (the reference)
- ``nustd.cluster``: Ray actors
- ``nustd.tasks``: asyncio tasks in this process
- ``nustd.threads``: threads in this process

This module holds no implementation, only what they share:

- ``ExecutorFabric``: the base fabric, every verb present and raising
  ``Unsupported`` unless the class declares the capability.
- the capability table (``CAPS``, ``has``, ``require``; see ``fabric``).
- ``Status`` and the closed word sets: ``STATES``, ``EXITS`` (tasks),
  ``CAUSES`` (workers), ``LET_GO`` / ``let_go``, and the rules ``exit_of``
  and ``cause_of``.
- the errors: ``ExecutorError``, ``Unsupported``, ``UnknownHandle``,
  ``WorkerGone``, ``ExecutorClosed``, ``Cancelled``.
- handles: plain JSON-safe dicts carrying ``kind``, ``level`` and ``id``
  (``Handle``, ``kind_of``, ``is_task``, ``worker_of``, ``new_ids``).
- ``TaskSignal``: the cooperative interrupt flag bound per task.
- ``ExecutorRef``: the tagged ref every executor ref subclasses; the base
  form resolves the executor from a handle's kind.
- the generic interactions (``Launch``, ``Workers``, ``Teleport``,
  ``Dispatch``, ``Revoke``, ``Interrupt``, ``Cancel``, ``Stop``, ``Kill``,
  ``Status``, ``Wait``, ``IsInterrupted``, ``UntilInterrupted``) and their
  ops (``ops.launch()`` ... ``ops.until_interrupted()``).
- ``Facade``: the base of every module's ``Executor`` class.
- ``kinds``: kind to fabric class, for status and kill by handle.
- ``TaskBook``: in-process task records with exit waits.

Two kinds of handle. A worker handle (mp, cluster) is a place: a process or
an actor. A task handle (all four) is one dispatched body. Every verb takes
a handle.

Verbs by task state:

- pending: ``revoke`` (drop it, it never starts)
- running: ``interrupt`` (cooperative flag), ``cancel`` (raise into the
  body), ``stop`` (graceful drain), ``kill`` (forced)

Threads have revoke and interrupt; tasks all but kill; mp and cluster all.
A missing verb raises ``Unsupported`` before anything happens.

Guarantees every executor keeps:

- No caller context crosses. A body sees the executor's base context, its
  ``init``, the shipped args, and its own ``TaskSignal``.
- Cancelling a ``Teleport`` cancels the body where it runs.
- ``Stop`` and ``Kill`` finish their effect even when the caller is cancelled.
- Handles are JSON-safe, carry their kind, and ids are never reused.
- A dispatched body's error never raises at the dispatcher: it is kept on
  its Status and logged (logger ``nustd.<kind>``).
- A dispatched task's exception never ends its siblings. Crash isolation is
  cap ``isolate`` only.

Nesting: a body can provide an executor (in a worker's ``init``, or inside
the body). Interrupts do not cascade into a nested executor (its tasks have
their own signals); cancels do, because cancelling a body unwinds its
bracket. A prog that wants to forward an interrupt composes
``Race(until_interrupted() >> inner.interrupt(child), ...)``.
"""

from __future__ import annotations

from . import kinds, ops
from ._book import TaskBook, TaskRecord
from .errors import (
    Cancelled,
    ExecutorClosed,
    ExecutorError,
    UnknownHandle,
    Unsupported,
    WorkerGone,
)
from .fabric import CAPS, REQUIRED, VERB_CAP, ExecutorFabric, has, require
from .facade import Facade
from .handle import Handle, Ids, is_handle, is_task, kind_of, new_ids, worker_of
from .interactions import (
    Cancel,
    Dispatch,
    Interrupt,
    IsInterrupted,
    Kill,
    Launch,
    Revoke,
    Status,
    Stop,
    Teleport,
    UntilInterrupted,
    Wait,
    Workers,
)
from .ops import interrupted, until_interrupted
from .refs import BY_HANDLE, ExecutorRef
from .signal import TaskSignal, bind_signal, signal_of
from .status import (
    CAUSES,
    EXITS,
    LET_GO,
    LOST_CAUSES,
    STATES,
    VERB_EXITS,
    cause_of,
    exit_of,
    let_go,
    stronger,
)
from .status import Status as StatusRecord


__all__ = [
    "BY_HANDLE",
    "CAPS",
    "CAUSES",
    "EXITS",
    "LET_GO",
    "LOST_CAUSES",
    "REQUIRED",
    "STATES",
    "VERB_CAP",
    "VERB_EXITS",
    "Cancel",
    "Cancelled",
    "Dispatch",
    "ExecutorClosed",
    "ExecutorError",
    "ExecutorFabric",
    "ExecutorRef",
    "Facade",
    "Handle",
    "Ids",
    "Interrupt",
    "IsInterrupted",
    "Kill",
    "Launch",
    "Revoke",
    "Status",
    "StatusRecord",
    "Stop",
    "TaskBook",
    "TaskRecord",
    "TaskSignal",
    "Teleport",
    "UnknownHandle",
    "Unsupported",
    "UntilInterrupted",
    "Wait",
    "WorkerGone",
    "Workers",
    "bind_signal",
    "cause_of",
    "exit_of",
    "has",
    "interrupted",
    "is_handle",
    "is_task",
    "kind_of",
    "kinds",
    "let_go",
    "new_ids",
    "ops",
    "require",
    "signal_of",
    "stronger",
    "until_interrupted",
    "worker_of",
]
