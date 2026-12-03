"""Presets over ``nustd.tasks``: the bracket that stands a task group up.

``group(...)`` is the ``Provide`` a program puts around the tree that
dispatches tasks. Every ``TaskGroup`` knob is a keyword, plus ``tags`` and
``body``::

    prog = tasks.group(
        name="cells",
        limit=8,
        body=nu.let(lambda h: tasks.wait(h), h=tasks.dispatch(child)),
    )

Leaving the bracket revokes pending tasks and stops the running ones within
``grace``. Re-exported as ``nustd.tasks.group``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.lang import Literal

from .fabric import TaskGroup


if TYPE_CHECKING:
    from collections.abc import Sequence

    from nu.lang import Bracket, Nu


__all__ = ["group"]


def group(
    *,
    name: str = "nu",
    limit: int | None = None,
    grace: float = 5.0,
    init: Bracket | None = None,
    strict: bool = False,
    tags: Sequence[object] = (),
    body: Nu | None = None,
) -> Provide:
    """Stands up a ``TaskGroup`` for the body's duration and ends every task at the end.

    Args:
        name: the group's name, carried on its handles.
        limit: at most this many tasks run at once; the rest wait pending.
            None runs them all at once.
        grace: the budget for ``stop`` and for the close.
        init: a bracket entered once in the provide-site Context; every task
            sees what it binds.
        strict: round-trip every body through ``nu.lang.wire`` at dispatch,
            so what could not cross to an mp worker fails here too.
        tags: tags for the binding; read one back with ``TaskGroupRef(tag)``.
        body: the tree that runs with the group bound. Leave it out to use
            the preset inside a ``With``, or as an mp worker's ``init``.

    Notes:
        - Async only (``nu.arun``).
        - Every knob is a config child of the ``Provide``, so each can be
          computed. ``init`` is a bracket the group opens, so it is quoted
          as a Literal.

    Yields:
        A ``Provide`` bracket binding the ``TaskGroup``; transparent, it
        yields whatever ``body`` yields.

    Example:
        nu.arun(mp.pool(init=tasks.group(limit=8), body=tree))
    """
    kwargs = {
        "name": name,
        "limit": limit,
        "grace": grace,
        "init": Literal(init),
        "strict": strict,
    }
    return Provide(TaskGroup, kwargs=kwargs, body=body, tags=tuple(tags))
