"""``ProcessPoolRef``: the fabric ref that resolves the ``ProcessPool`` bound on ctx.

A ``PoolRef`` naming ``ProcessPool``: ``ProcessPoolRef()`` reads the untagged
pool, ``ProcessPoolRef("gpu")`` the one a ``pool(..., tags=("gpu",))`` bound,
so two pools can live in one scope. The tag is a config child after the
fabric type, so it can be computed (``ProcessPoolRef(Cfg.pool_tag)``).

The verbs live on the facade (``mp.Pool("gpu")``) and the module ops.
"""

from __future__ import annotations

from nustd.pool.refs import PoolRef

from .resources import ProcessPool


__all__ = ["ProcessPoolRef"]


class ProcessPoolRef(PoolRef):
    """The ``ProcessPool`` bound on the Context, at ``tag`` when one is given.

    Args:
        tag: the tag the pool was bound under (``pool(..., tags=(tag,))`` or
            ``Provide(ProcessPool, ..., tag=tag)``), or a term yielding it.
            Omit it for the untagged pool.

    Notes:
        - Reading it is a lookup and nothing else.
        - A tagless ref never reads a tagged pool, and a tagged one never
          falls back to the untagged pool.
        - The lookup runs against whichever Context is in force where the ref
          sits, so a ``ProcessPoolRef`` inside a run reads its carrier
          process's own Context, not the parent's.

    Yields:
        The bound ``ProcessPool``. NULL when nothing is bound at that tag.

    Example:
        gpu = mp.Pool("gpu")
        mp.pool(name="cells", tags=("gpu",), body=nu.let(lambda c: gpu.stop(c), c=gpu.launch()))
    """

    fabric = ProcessPool
