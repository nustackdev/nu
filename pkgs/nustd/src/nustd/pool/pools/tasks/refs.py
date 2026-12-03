"""``TaskPoolRef``: the pool ref that resolves the ``TaskPool`` bound on ctx.

``TaskPoolRef()`` reads the untagged pool, ``TaskPoolRef("io")`` the one a
``pool(..., tags=("io",))`` bound, else the untagged one (the Context's
rule). The tag is a config child, so it can be computed. The facade puts it
in slot 0 of every atom it builds.
"""

from __future__ import annotations

from nustd.pool.refs import PoolRef

from .fabric import TaskPool


__all__ = ["TaskPoolRef"]


class TaskPoolRef(PoolRef):
    """The ``TaskPool`` bound on the Context, at ``tag`` when one is given.

    Args:
        tag: the tag the pool was bound under, or a term yielding it. Omit
            it for the untagged pool.

    Yields:
        The bound ``TaskPool``. NULL when nothing is bound at that tag.
    """

    fabric = TaskPool
