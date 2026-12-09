"""nustd.pool.pools.cluster - Ray actors as one pool: the cluster mirror of ``mp``.

A pool (kind ``"cluster"``, see ``nustd.pool``) with every capability but
the sync runner: carrier handles (an actor) and run handles (one Nu body on
one), each verb by handle.

- ``ActorPool`` - the fabric: the actors one bracket owns. Restarts are off;
  a non-detached actor dies with whoever created it, so nothing outlives the
  host.
- ``pool(...)`` - the preset ``Provide`` that stands one up.
- ``Pool`` - the facade: ``cluster.Pool("gpu").dispatch(body)``.
- the ops, the facade with no tag: ``launch``, ``carriers``, ``dispatch``,
  ``teleport``, ``revoke``, ``interrupt``, ``cancel``, ``stop``, ``kill``,
  ``status``, ``wait``, plus ``interrupted`` and ``until_interrupted`` for
  the body.
- ``RayCluster`` / ``RayClusterRef`` - the Ray connection the pool runs in.
- ``ActorPoolRef`` - the ref the facade puts in slot 0 of every atom it builds.

Typical shape::

    nu.Provide(cluster.RayCluster, kwargs={"address": "ray://10.0.0.1:10001"},
        body=cluster.pool(name="cells", node="blue",
            body=nu.let(lambda c: cluster.teleport(work, c), c=cluster.launch()),
        ),
    )

Cancelling a ``Teleport`` cancels its run on the actor. Async only: run with
``nu.arun``. Bodies and their values cross through Ray's serializer, so they
must be picklable, and a stream body cannot come back; reduce it first.
Under Ray Client a body goes as ``ray.cloudpickle`` bytes the actor loads
itself, with the Ray objects it holds (object refs, actor handles) sent
beside them through Ray Client: one that cannot load fails its own run,
not the client connection.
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
from .fabric import ActorPool
from .fabric.resources import RayCluster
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
from .refs import ActorPoolRef, RayClusterRef


__all__ = [
    "ActorPool",
    "ActorPoolRef",
    "Cancelled",
    "CarrierGone",
    "CarrierStatus",
    "Pool",
    "PoolClosed",
    "RayCluster",
    "RayClusterRef",
    "RunStatus",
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
