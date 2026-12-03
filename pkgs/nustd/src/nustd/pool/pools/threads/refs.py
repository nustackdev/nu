"""``ThreadPoolRef``: the pool ref that resolves the ``ThreadPool`` bound on ctx.

``ThreadPoolRef()`` reads the untagged pool, ``ThreadPoolRef("io")`` the one a
``pool(..., tags=("io",))`` bound, else the untagged one (the Context's
rule). The tag is a config child, so it can be computed. The facade puts it
in slot 0 of every atom it builds.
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
