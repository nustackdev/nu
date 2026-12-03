"""``threads.Pool``: the threads pool as a facade over its ops, addressed by tag.

``threads.Pool().dispatch(body)`` and ``threads.dispatch(body)`` build the same
term; ``threads.Pool("gpu")`` addresses the pool bound under tag ``"gpu"``.
Every method lives on ``nustd.pool.Pool``; a verb this pool lacks raises
``Unsupported`` when called.
"""

from __future__ import annotations

from nustd import pool

from .fabric import ThreadPool
from .refs import ThreadPoolRef


__all__ = ["Pool"]


class Pool(pool.Pool):
    """The ``nustd.pool.pools.threads`` pool, by tag."""

    ref = ThreadPoolRef
    fabric = ThreadPool
