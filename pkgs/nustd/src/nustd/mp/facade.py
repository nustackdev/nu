"""``mp.Executor``: the worker pool as a facade over its ops, addressed by tag.

``mp.Executor().dispatch(body)`` and ``mp.dispatch(body)`` build the same
term; ``mp.Executor("gpu")`` addresses the pool bound under tag ``"gpu"``.
Every method lives on ``nustd.executor.Facade``.
"""

from __future__ import annotations

from nustd.executor import Facade

from .refs import PoolRef
from .resources import WorkerPool


__all__ = ["Executor"]


class Executor(Facade):
    """The ``nustd.mp`` worker pool, with every executor verb."""

    ref = PoolRef
    fabric = WorkerPool
