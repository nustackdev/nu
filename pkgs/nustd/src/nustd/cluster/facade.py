"""``cluster.Executor``: the actor pool as a facade over its ops, addressed by tag.

``cluster.Executor().dispatch(body)`` and ``cluster.dispatch(body)`` build the
same term; ``cluster.Executor("gpu")`` addresses the pool bound under tag
``"gpu"``. Every method lives on ``nustd.executor.Facade``.
"""

from __future__ import annotations

from nustd.executor import Facade

from .fabric import ActorPool
from .refs import ActorPoolRef


__all__ = ["Executor"]


class Executor(Facade):
    """The ``nustd.cluster`` actor pool, with every executor verb but the sync runner."""

    ref = ActorPoolRef
    fabric = ActorPool
