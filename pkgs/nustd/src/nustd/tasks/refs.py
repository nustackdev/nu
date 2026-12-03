"""``TaskGroupRef``: the fabric ref that resolves the ``TaskGroup`` bound on ctx.

``TaskGroupRef()`` reads the untagged group, ``TaskGroupRef("io")`` the one a
``group(..., tags=("io",))`` bound. The tag is a config child after the
fabric type, so it can be computed.
"""

from __future__ import annotations

from nustd.executor.refs import ExecutorRef

from .fabric import TaskGroup


__all__ = ["TaskGroupRef"]


class TaskGroupRef(ExecutorRef):
    """The ``TaskGroup`` bound on the Context, at ``tag`` when one is given.

    Args:
        tag: the tag the group was bound under, or a term yielding it. Omit
            it for the untagged group.

    Yields:
        The bound ``TaskGroup``. NULL when nothing is bound at that tag.
    """

    fabric = TaskGroup
