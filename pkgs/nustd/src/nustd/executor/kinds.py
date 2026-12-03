"""The kind registry: which fabric class answers for a handle's ``kind``.

Lazy: a kind's module is imported only when a handle of that kind is
resolved, so ``nustd.executor`` never pulls ray, and ``status`` / ``kill``
by handle work in a process that never opened that executor.

Every executor's fabric lives at the path below. A new executor adds its
line here.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from collections.abc import Mapping

    from nu.lang.runtime import Context

    from .fabric import ExecutorFabric


__all__ = ["KINDS", "fabric_of", "resolve"]


KINDS: dict[str, str] = {
    "mp": "nustd.mp.resources:WorkerPool",
    "cluster": "nustd.cluster.fabric:ActorPool",
    "tasks": "nustd.tasks.fabric:TaskGroup",
    "threads": "nustd.threads.fabric:ThreadPool",
}


def fabric_of(kind: str) -> type[ExecutorFabric]:
    """The fabric class for ``kind``.

    Raises:
        KeyError: no executor of that kind is registered.
    """
    try:
        path = KINDS[kind]
    except KeyError:
        msg = f"no executor kind {kind!r}; known: {sorted(KINDS)}"
        raise KeyError(msg) from None
    module, _, name = path.partition(":")
    return getattr(importlib.import_module(module), name)


def resolve(
    handle: Mapping[str, object], ctx: Context | None = None, *tags: object
) -> ExecutorFabric | type[ExecutorFabric]:
    """Who answers for ``handle``: the bound executor of its kind that issued it, else the class.

    The class answers through its classmethods ``probe`` and ``reap``. An
    instance answers through ``status`` and ``akill`` (which themselves fall
    back to those for a handle another instance issued).
    """
    cls = fabric_of(str(handle["kind"]))
    if ctx is not None and ctx.has(cls, *tags):
        bound = ctx.get(cls, *tags)
        if isinstance(bound, cls) and bound.owns(handle):
            return bound
    return cls
