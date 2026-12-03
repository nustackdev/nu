"""``tasks.Executor``: the task group as a facade over its ops, addressed by tag.

``tasks.Executor().dispatch(body)`` and ``tasks.dispatch(body)`` build the
same term; ``tasks.Executor("io")`` addresses the group bound under tag
``"io"``. Every method lives on ``nustd.executor.Facade``; ``launch``,
``workers``, ``teleport`` and ``kill`` raise ``Unsupported`` when called.
"""

from __future__ import annotations

from nustd.executor import Facade

from .fabric import TaskGroup
from .refs import TaskGroupRef


__all__ = ["Executor"]


class Executor(Facade):
    """The ``nustd.tasks`` group: dispatch, revoke, interrupt, cancel, stop, status, wait."""

    ref = TaskGroupRef
    fabric = TaskGroup
