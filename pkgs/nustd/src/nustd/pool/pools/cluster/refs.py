"""Refs into the cluster: ``RayClusterRef`` and ``ActorPoolRef``.

- ``RayClusterRef`` reads the bound ``RayCluster`` on the Context. Singleton;
  no tag.
- ``ActorPoolRef(tag)`` reads the ``ActorPool`` bound at ``tag``, the
  ``PoolRef`` the cluster facade puts in slot 0 of every atom it builds.
  ``ActorPoolRef()`` reads the untagged pool, ``ActorPoolRef("gpu")`` the
  one a ``cluster.pool(..., tags=("gpu",))`` bound, else the untagged one
  (the Context's rule). The tag is a config child, so it can be computed.
"""

from __future__ import annotations

from nu.context import FabricRef
from nustd.pool.refs import PoolRef

from .fabric import ActorPool
from .fabric.resources import RayCluster


__all__ = ["ActorPoolRef", "RayClusterRef"]


class RayClusterRef(FabricRef):
    """The ``RayCluster`` bound on the Context.

    Notes:
        - Singleton. A cluster handle is bound untagged, so there is no
          address to give.
        - Reading is a lookup and nothing else. Connecting to ray, or
          starting it, is the ``RayCluster`` resource's own setup when it is
          provided.

    Yields:
        The bound ``RayCluster``. NULL when no cluster is bound.

    Example:
        Provide(RayCluster, kwargs={"address": "auto"},
            body=RayClusterRef().exists(),
        )
    """

    fabric = RayCluster


class ActorPoolRef(PoolRef):
    """The ``ActorPool`` bound on the Context, at ``tag`` when one is given.

    Args:
        tag: the tag the pool was bound under (``cluster.pool(...,
            tags=(tag,))``), or a term yielding it. Omit it for the untagged
            pool.

    Notes:
        - Reading it is a lookup and nothing else. No actor is contacted.
        - The lookup runs against whichever Context is in force where the
          ref sits, so inside a run on an actor it reads the
          actor's own Context, not the driver's.

    Yields:
        The bound ``ActorPool``. NULL when nothing is bound at that tag.

    Example:
        ActorPoolRef()        # the untagged pool
        ActorPoolRef("gpu")   # the pool bound under "gpu", else the untagged one
    """

    fabric = ActorPool
