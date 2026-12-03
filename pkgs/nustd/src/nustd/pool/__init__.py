"""nustd.pool - the pool protocol: one interface over every place a Nu body can run.

Three nouns::

    pool       a bracket on the Context that accepts Nu bodies; concurrency lives here
      carrier  where one body runs at a time; the pool provisions it
        run    one Nu body being evaluated

- **pool**: opened by its preset (``mp.pool(...)``, ``cluster.pool(...)``,
  ``threads.pool(...)``, ``tasks.pool(...)``), closed when the bracket ends.
  Accepts runs, provisions carriers, answers for both.
- **carrier**: a place with its own Context where runs execute: a process
  (mp), an actor (cluster), a thread (threads), an asyncio task (tasks).
  Every pool lets you hold one (``launch``, then dispatch onto it). By
  default a run's carrier is picked by the pool and never seen.
- **run**: one Nu body evaluating on one carrier. It has a handle, a
  lifecycle and an exit. A run is the same thing in every pool; only its
  carrier differs.

The pools live in ``nustd.pool.pools`` (``mp``, ``cluster``, ``threads``,
``tasks``) and depend on this module, never the reverse: the protocol names
no pool.

**A carrier runs one Nu at a time. Concurrency is the pool's**: many
carriers, one run each. Every pool has the same structure and differs only
in missing capabilities. A run can wait as ``pending`` in two places:

- the pool queue: every pool takes ``limit`` (max carriers at once). A run
  the pool places itself waits here while the pool is at its limit.
- a held carrier's queue: a run sent to a held carrier while it is busy
  waits on that carrier.

Concurrency inside a carrier is nesting: the carrier's ``ctx`` opens a pool
of its own, and short runs sent to the carrier use it::

    w = MP.launch(ctx=tasks.pool(limit=4))    # the inner pool lives in w's ctx
    h = MP.teleport(TASKS.dispatch(job), w)   # a short run, yields the inner run's handle
    MP.teleport(TASKS.status(h), w)           # later, the same way

A carrier's ``ctx`` is the part of the tree it keeps open for its whole
life: a bracket entered once when it comes up and torn down once when it
stops (a forced ``kill`` skips teardown). Set on the pool (every carrier it
provisions gets its own) or per carrier (``launch(ctx=...)``, overrides the
pool's). Never shared across carriers. A run sees the provide site's
Context, plus its carrier's ctx, plus its own ``RunSignal``.

Verbs, by noun (gated by caps; a missing cap raises ``Unsupported`` before
anything runs):

- runs: ``dispatch(body, carrier=None)``, ``teleport(body, carrier=None)``,
  ``revoke(run)``, ``interrupt(run)``, ``cancel(run)``.
- carriers: ``launch(ctx=None)``, ``carriers()``.
- either: ``stop(target, grace)``, ``kill(target)``, ``status(target)``,
  ``wait(target, timeout)``. ``kill(run)`` ends its carrier; stopping or
  killing a carrier ends its run ``stopped`` / ``killed`` and its queued
  runs ``revoked``.
- in a body: ``interrupted()``, ``until_interrupted()``.

Layout: the Nu surface on top (``refs``, ``interactions``, ``ops``,
``facade``), the Python implementation under ``fabric/`` (``PoolFabric`` and
the caps, ``handle``, ``book``, ``records``, ``signal``, ``errors``). Each
pool has the same split. What lives here:

- ``PoolFabric``: the base fabric, every verb present and raising
  ``Unsupported`` unless the class declares the capability; ``CAPS``,
  ``has``, ``require``.
- the records: ``RunStatus`` and ``CarrierStatus``, the word sets
  ``STATES``, ``EXITS`` (runs), ``CAUSES`` (carriers), ``LET_GO`` /
  ``let_go``, and the exit rule ``exit_of``.
- the errors: ``PoolError``, ``Unsupported``, ``UnknownHandle``,
  ``CarrierGone``, ``PoolClosed``, ``Cancelled``.
- handles: plain JSON-safe dicts, a carrier handle ``{"kind", "carrier",
  ...}`` and a run handle ``{"kind", "run", ...}`` plus its carrier's keys
  (``Handle``, ``is_run``, ``is_carrier``, ``carrier_of``, ``id_of``,
  ``kind_of``, ``new_ids``).
- ``RunSignal``: the cooperative interrupt flag bound per run.
- ``RunBook``: in-process run records with both queues and exit waits.
- ``PoolRef``: the tagged ref every pool ref subclasses; never used bare.
- the generic interactions (``Launch``, ``Carriers``, ``Dispatch``,
  ``Teleport``, ``Revoke``, ``Interrupt``, ``Cancel``, ``Stop``, ``Kill``,
  ``Status``, ``Wait``, ``IsInterrupted``, ``UntilInterrupted``) and their
  ops (``ops.launch()`` ... ``ops.until_interrupted()``), bases each pool
  module subclasses with its own ref.
- ``Pool``: the base of every pool module's facade.

Guarantees every pool keeps:

- No caller context crosses.
- Cancelling a ``Teleport`` cancels the run where it runs.
- ``Stop`` and ``Kill`` finish their effect even when the caller is cancelled.
- Handles are JSON-safe, carry their kind, and ids are never reused.
- A run's error never raises at the dispatcher: it is kept on its status
  and logged (logger ``nustd.<kind>``).
- A run's exception never ends another run. Crash isolation is cap
  ``isolate`` only.
- Interrupts do not cascade into a nested pool (its runs have their own
  signals); cancels do, because cancelling a body unwinds its bracket.
"""

from __future__ import annotations

from nustd.pool.fabric import CAPS, REQUIRED, VERB_CAP, PoolFabric, has, require
from nustd.pool.fabric.book import QUEUES, RunBook, RunRecord
from nustd.pool.fabric.errors import (
    Cancelled,
    CarrierGone,
    PoolClosed,
    PoolError,
    UnknownHandle,
    Unsupported,
)
from nustd.pool.fabric.handle import (
    RUN_KEYS,
    Handle,
    Ids,
    carrier_of,
    id_of,
    is_carrier,
    is_handle,
    is_run,
    kind_of,
    new_ids,
)
from nustd.pool.fabric.records import (
    CAUSES,
    EXITS,
    LET_GO,
    LOST_CAUSES,
    STATES,
    VERB_EXITS,
    CarrierStatus,
    RunStatus,
    exit_of,
    let_go,
    stronger,
)
from nustd.pool.fabric.signal import RunSignal, bind_signal, signal_of

from . import ops
from .facade import Pool
from .interactions import (
    Cancel,
    Carriers,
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
)
from .ops import interrupted, until_interrupted
from .refs import PoolRef


__all__ = [
    "CAPS",
    "CAUSES",
    "EXITS",
    "LET_GO",
    "LOST_CAUSES",
    "QUEUES",
    "REQUIRED",
    "RUN_KEYS",
    "STATES",
    "VERB_CAP",
    "VERB_EXITS",
    "Cancel",
    "Cancelled",
    "CarrierGone",
    "CarrierStatus",
    "Carriers",
    "Dispatch",
    "Handle",
    "Ids",
    "Interrupt",
    "IsInterrupted",
    "Kill",
    "Launch",
    "Pool",
    "PoolClosed",
    "PoolError",
    "PoolFabric",
    "PoolRef",
    "Revoke",
    "RunBook",
    "RunRecord",
    "RunSignal",
    "RunStatus",
    "Status",
    "Stop",
    "Teleport",
    "UnknownHandle",
    "Unsupported",
    "UntilInterrupted",
    "Wait",
    "bind_signal",
    "carrier_of",
    "exit_of",
    "has",
    "id_of",
    "interrupted",
    "is_carrier",
    "is_handle",
    "is_run",
    "kind_of",
    "let_go",
    "new_ids",
    "ops",
    "require",
    "signal_of",
    "stronger",
    "until_interrupted",
]
