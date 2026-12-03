"""nustd.cluster - Ray actors as one executor: the cluster mirror of ``nustd.mp``.

An executor (kind ``"cluster"``, see ``nustd.executor``) with every
capability but the sync runner: worker handles (an actor) and task handles
(one dispatched body), each verb by handle.

- ``ActorPool`` - the fabric: the actors one bracket owns. Restarts are off;
  a non-detached actor dies with whoever created it, so nothing outlives the
  host.
- ``pool(...)`` - the preset ``Provide`` that stands one up.
- ``Executor`` - the facade: ``cluster.Executor("gpu").dispatch(body)``.
- the ops, one line each over the untagged pool: ``launch``, ``workers``,
  ``teleport``, ``dispatch``, ``revoke``, ``interrupt``, ``cancel``,
  ``stop``, ``kill``, ``status``, ``wait``, plus ``interrupted`` and
  ``until_interrupted`` for the body.
- the interactions underneath: ``Launch``, ``Workers``, ``Teleport``,
  ``Dispatch``, ``Revoke``, ``Interrupt``, ``Cancel``, ``Stop``, ``Kill``,
  ``Status``, ``Wait``.
- ``RayCluster`` / ``RayClusterRef`` - the Ray connection the pool runs in.
- ``ActorPoolRef`` - the ref every interaction holds in slot 0.

Typical shape::

    ex = cluster.Executor()
    nu.Provide(cluster.RayCluster, kwargs={"address": "ray://10.0.0.1:10001"},
        body=cluster.pool(name="cells", node="blue",
            body=nu.let(lambda w: ex.teleport(work, w), w=ex.launch()),
        ),
    )

Cancelling a ``Teleport`` cancels its body on the actor. Async only: run with
``nu.arun``. Bodies and their values cross through Ray's serializer, so they
must be picklable, and a stream body cannot come back; reduce it first.
"""

from __future__ import annotations

from nustd.executor.errors import Cancelled, ExecutorClosed, UnknownHandle, Unsupported, WorkerGone
from nustd.executor.status import Status as StatusRecord

from . import ops, presets
from .fabric import ActorPool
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
from .refs import ActorPoolRef, RayClusterRef
from .resources import RayCluster


__all__ = [
    "ActorPool",
    "ActorPoolRef",
    "Cancel",
    "Cancelled",
    "Dispatch",
    "Executor",
    "ExecutorClosed",
    "Interrupt",
    "Kill",
    "Launch",
    "RayCluster",
    "RayClusterRef",
    "Revoke",
    "Status",
    "StatusRecord",
    "Stop",
    "Teleport",
    "UnknownHandle",
    "Unsupported",
    "Wait",
    "WorkerGone",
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
