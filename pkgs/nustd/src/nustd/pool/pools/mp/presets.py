"""Presets over ``nustd.pool.pools.mp``: the bracket that stands a pool up.

``pool(...)`` is the ``Provide`` a program puts around the tree that uses the
carriers. Every ``ProcessPool`` knob is a keyword here, plus ``tags`` for a
pool that is not the only one in scope, and ``body`` for the tree itself::

    prog = mp.pool(
        name="cells",
        ctx=nu.let(Ticks, None),
        limit=4,
        spares=2,
        grace=5.0,
        body=nu.let(lambda c: mp.stop(c), c=mp.launch()),
    )

Leaving the bracket stops every carrier still up, all at once, within
``grace``. It is re-exported at package level as ``mp.pool``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.lang import Literal

from .resources import ProcessPool


if TYPE_CHECKING:
    from collections.abc import Sequence

    from nu.lang import Bracket, Nu


__all__ = ["pool"]


def pool(
    *,
    ctx: Bracket | None = None,
    name: str = "nu",
    limit: int | None = None,
    grace: float = 5.0,
    spares: int = 0,
    ready_timeout: float = 30.0,
    ack_timeout: float = 10.0,
    start_method: str = "spawn",
    tags: Sequence[object] = (),
    body: Nu | None = None,
) -> Provide:
    """Stands up a ``ProcessPool`` for the body's duration and stops every carrier at the end.

    Args:
        ctx: the bracket each carrier enters once, inside its own process,
            and tears down when it stops; each carrier holds its own.
            ``Launch`` can override it per carrier.
        name: the pool's name; ``ps`` shows each carrier as
            ``nu:{name}-{id}``.
        limit: the most carriers the pool places for its own runs at once
            (``carrier=None``); runs past it wait ``pending`` in the pool
            queue. None for no bound. Held carriers do not count.
        grace: the budget for ending a carrier, and for the close: the
            ``stop`` frame, then SIGINT at 60%, SIGTERM at 80%, SIGKILL at
            95%, done by ``grace``.
        spares: warm carriers kept on a shelf so ``Launch`` takes one instead
            of waiting for a spawn. Zero keeps none.
        ready_timeout: how long a launch waits for a carrier's ``ready``.
        ack_timeout: how long a dispatch waits for the carrier's ack.
        start_method: ``"spawn"``, the only one supported.
        tags: tags for the binding, so two pools in one scope can be told
            apart; read one back with ``mp.Pool(tag)``.
        body: the tree that runs with the pool bound. Leave it out to use the
            preset inside a ``With``.

    Notes:
        - Every knob is a config child of the ``Provide``, so each can be
          computed. ``ctx`` is a bracket the carriers open, not run here,
          so it is quoted as a Literal.
        - Under ``nu.arun`` the close runs on the loop without blocking it;
          under ``nu.run`` it blocks the calling thread, never longer than
          ``grace`` plus a moment.

    Yields:
        A ``Provide`` bracket binding the ``ProcessPool``; transparent, it
        yields whatever ``body`` yields.

    Example:
        nu.run(mp.pool(name="cells", spares=1, body=tree))
    """
    kwargs = {
        # A term handed to the pool as data, not evaluated in this tree.
        "ctx": Literal(ctx),
        "name": name,
        "limit": limit,
        "grace": grace,
        "spares": spares,
        "ready_timeout": ready_timeout,
        "ack_timeout": ack_timeout,
        "start_method": start_method,
    }
    return Provide(ProcessPool, kwargs=kwargs, body=body, tags=tuple(tags))
