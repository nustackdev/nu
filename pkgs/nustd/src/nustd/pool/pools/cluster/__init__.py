"""nustd.pool.pools.cluster - Ray actors as one pool: the cluster mirror of ``mp``.

A pool (kind ``"cluster"``, see ``nustd.pool``) with every capability but
the sync runner: carrier handles (an actor) and run handles (one Nu body on
one), each verb by handle.

- ``ActorPool`` - the fabric: the actors one bracket owns. Restarts are off;
  a non-detached actor dies with whoever created it, so nothing outlives the
  host.
- ``pool(...)`` - the preset ``Provide`` that stands one up.
- ``Pool`` - the facade: ``cluster.Pool("gpu").dispatch(body)``.
- the ops, one line each over the untagged pool: ``launch``, ``carriers``,
  ``dispatch``, ``teleport``, ``revoke``, ``interrupt``, ``cancel``,
  ``stop``, ``kill``, ``status``, ``wait``, plus ``interrupted`` and
  ``until_interrupted`` for the body.
- the interactions underneath: ``Launch``, ``Carriers``, ``Dispatch``,
  ``Teleport``, ``Revoke``, ``Interrupt``, ``Cancel``, ``Stop``, ``Kill``,
  ``Status``, ``Wait``.
- ``RayCluster`` / ``RayClusterRef`` - the Ray connection the pool runs in.
- ``ActorPoolRef`` - the ref every interaction holds in slot 0.

Typical shape::

    nu.Provide(cluster.RayCluster, kwargs={"address": "ray://10.0.0.1:10001"},
        body=cluster.pool(name="cells", node="blue",
            body=nu.let(lambda c: cluster.teleport(work, c), c=cluster.launch()),
        ),
    )

Cancelling a ``Teleport`` cancels its run on the actor. Async only: run with
``nu.arun``. Bodies and their values cross through Ray's serializer, so they
must be picklable, and a stream body cannot come back; reduce it first.
"""

from __future__ import annotations

from nustd.pool.fabric.errors import Cancelled, CarrierGone, PoolClosed, UnknownHandle, Unsupported
from nustd.pool.fabric.records import CarrierStatus, RunStatus

from . import ops, presets
from .fabric import ActorPool
from .fabric.resources import RayCluster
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
from .refs import ActorPoolRef, RayClusterRef


__all__ = [
    "ActorPool",
    "ActorPoolRef",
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
    "RayCluster",
    "RayClusterRef",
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
