"""``threads.Executor``: the thread pool as a facade over its ops, addressed by tag.

``threads.Executor().dispatch(body)`` and ``threads.dispatch(body)`` build the
same term; ``threads.Executor("io")`` addresses the pool bound under tag
``"io"``. Every method lives on ``nustd.executor.Facade``; ``cancel``,
``stop``, ``kill``, ``launch``, ``workers`` and ``teleport`` raise
``Unsupported`` on the line they are called.
"""

from __future__ import annotations

from nustd.executor import Facade

from .fabric import ThreadPool
from .refs import ThreadPoolRef


__all__ = ["Executor"]


class Executor(Facade):
    """The ``nustd.threads`` pool: dispatch, revoke, interrupt, status, wait."""

    ref = ThreadPoolRef
    fabric = ThreadPool
