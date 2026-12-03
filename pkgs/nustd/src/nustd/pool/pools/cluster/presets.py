"""Presets over ``nustd.pool.pools.cluster``: the bracket that stands an actor pool up.

``pool(...)`` is the ``Provide`` a program puts around the tree that uses the
actors, inside a Ray connection (``RayCluster``, or a ``ray.init`` already
made). Every ``ActorPool`` knob is a keyword here, plus ``tags`` for a pool
that is not the only one in scope, and ``body`` for the tree itself::

    prog = nu.Provide(cluster.RayCluster, kwargs={"address": "ray://10.0.0.1:10001"},
        body=cluster.pool(
            name="cells",
            num_gpus=1,
            body=nu.let(lambda c: cluster.teleport(work, c), c=cluster.launch()),
        ),
    )

Leaving the bracket stops every actor still up, all at once, within
``grace``. It is re-exported at package level as ``cluster.pool``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.context import Provide
from nu.lang import Literal

from .fabric import ActorPool


if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from nu.lang import Bracket, Nu


__all__ = ["pool"]


def pool(
    *,
    ctx: Bracket | None = None,
    limit: int | None = None,
    name: str = "nu",
    grace: float = 5.0,
    ready_timeout: float = 60.0,
    ack_timeout: float = 30.0,
    num_cpus: float | None = None,
    num_gpus: float | None = None,
    node: str | None = None,
    resources: Mapping[str, float] | None = None,
    namespace: str | None = None,
    detached: bool = False,
    tags: Sequence[object] = (),
    body: Nu | None = None,
) -> Provide:
    """Stands up an ``ActorPool`` for the body's duration and stops every actor at the end.

    Args:
        ctx: the bracket each actor enters once, on the actor, and tears
            down when it stops; each actor holds its own. ``Launch`` can
            override it per carrier.
        limit: the most actors the pool places itself at once; None for no
            limit. Runs the pool places itself wait pending in the pool
            queue over it. Held actors (``launch``) never count.
        name: the pool's name, part of every actor's name.
        grace: the budget for ending an actor, and for the close.
        ready_timeout: how long a launch waits for an actor to be placed
            and ready.
        ack_timeout: how long a dispatch waits for the actor's ack.
        num_cpus: CPUs each actor reserves.
        num_gpus: GPUs each actor reserves.
        node: place every actor on this node (``"red"``, ``"blue"``).
        resources: custom Ray resources each actor reserves.
        namespace: the Ray namespace the actors are named in; the
            driver's when None.
        detached: actors outlive their driver. Off by default, so nothing
            outlives the host.
        tags: tags for the binding, so two pools in one scope can be told
            apart; read one back with ``cluster.Pool(tag)``.
        body: the tree that runs with the pool bound.

    Notes:
        - Every knob is a config child of the ``Provide``, so each can be
          computed. ``ctx`` and ``resources`` are quoted as Literals: the
          bracket runs on the actors, the dict is data.
        - Async only: run the tree with ``nu.arun``.

    Yields:
        A ``Provide`` bracket binding the ``ActorPool``; transparent, it
        yields whatever ``body`` yields.
    """
    kwargs = {
        # Terms handed to the pool as data, not evaluated in this tree.
        "ctx": Literal(ctx),
        "resources": Literal(dict(resources) if resources else None),
        "limit": limit,
        "name": name,
        "grace": grace,
        "ready_timeout": ready_timeout,
        "ack_timeout": ack_timeout,
        "num_cpus": num_cpus,
        "num_gpus": num_gpus,
        "node": node,
        "namespace": namespace,
        "detached": detached,
    }
    return Provide(ActorPool, kwargs=kwargs, body=body, tags=tuple(tags))
