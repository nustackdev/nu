"""``tasks.Pool``: the tasks pool as a facade over its ops, addressed by tag.

``tasks.Pool().dispatch(body)`` and ``tasks.dispatch(body)`` build the same
term; ``tasks.Pool("gpu")`` addresses the pool bound under tag ``"gpu"``.
Every method lives on ``nustd.pool.Pool``; a verb this pool lacks raises
``Unsupported`` when called.
"""

from __future__ import annotations

from nustd import pool

from .fabric import TaskPool
from .refs import TaskPoolRef


__all__ = ["Pool"]


class Pool(pool.Pool):
    """The ``nustd.pool.pools.tasks`` pool, by tag."""

    ref = TaskPoolRef
    fabric = TaskPool
