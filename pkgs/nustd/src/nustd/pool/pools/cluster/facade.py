"""``cluster.Pool``: the cluster pool as a facade over its ops, addressed by tag.

``cluster.Pool().dispatch(body)`` and ``cluster.dispatch(body)`` build the same
term; ``cluster.Pool("gpu")`` addresses the pool bound under tag ``"gpu"``.
Every method lives on ``nustd.pool.Pool``; a verb this pool lacks raises
``Unsupported`` when called.
"""

from __future__ import annotations

from nustd import pool

from .fabric import ActorPool
from .refs import ActorPoolRef


__all__ = ["Pool"]


class Pool(pool.Pool):
    """The ``nustd.pool.pools.cluster`` pool, by tag."""

    ref = ActorPoolRef
    fabric = ActorPool
