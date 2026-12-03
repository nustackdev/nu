"""``mp.Pool``: the mp pool as a facade over its ops, addressed by tag.

``mp.Pool().dispatch(body)`` and ``mp.dispatch(body)`` build the same
term; ``mp.Pool("gpu")`` addresses the pool bound under tag ``"gpu"``.
Every method lives on ``nustd.pool.Pool``; a verb this pool lacks raises
``Unsupported`` when called.
"""

from __future__ import annotations

from nustd import pool

from .refs import ProcessPoolRef
from .resources import ProcessPool


__all__ = ["Pool"]


class Pool(pool.Pool):
    """The ``nustd.pool.pools.mp`` pool, by tag."""

    ref = ProcessPoolRef
    fabric = ProcessPool
