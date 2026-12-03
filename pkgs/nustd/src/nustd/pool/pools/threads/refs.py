"""``ThreadPoolRef``: the pool ref that resolves the ``ThreadPool`` bound on ctx.

``ThreadPoolRef()`` reads the untagged pool, ``ThreadPoolRef("io")`` the one a
``pool(..., tags=("io",))`` bound. The tag is a config child, so it can be
computed. Slot 0 of every ``nustd.pool.pools.threads`` interaction.
"""

from __future__ import annotations

from nustd.pool.refs import PoolRef

from .fabric import ThreadPool


__all__ = ["ThreadPoolRef"]


class ThreadPoolRef(PoolRef):
    """The ``ThreadPool`` bound on the Context, at ``tag`` when one is given.

    Args:
        tag: the tag the pool was bound under, or a term yielding it. Omit
            it for the untagged pool.

    Yields:
        The bound ``ThreadPool``. NULL when nothing is bound at that tag.
    """

    fabric = ThreadPool
