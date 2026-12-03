"""``PoolRef``: the fabric ref that resolves the ``WorkerPool`` bound on ctx.

An ``ExecutorRef`` naming ``WorkerPool``: ``PoolRef()`` reads the untagged
pool, ``PoolRef("gpu")`` the one a ``pool(..., tags=("gpu",))`` bound, so two
pools can live in one scope. The tag is a config child after the fabric
type, so it can be computed (``PoolRef(Cfg.pool_tag)``).

The verbs live on the facade (``mp.Executor("gpu")``) and the module ops.
"""

from __future__ import annotations

from nustd.executor.refs import ExecutorRef

from .resources import WorkerPool


__all__ = ["PoolRef"]


class PoolRef(ExecutorRef):
    """The ``WorkerPool`` bound on the Context, at ``tag`` when one is given.

    Args:
        tag: the tag the pool was bound under (``pool(..., tags=(tag,))`` or
            ``Provide(WorkerPool, ..., tag=tag)``), or a term yielding it.
            Omit it for the untagged pool.

    Notes:
        - Reading it is a lookup and nothing else.
        - A tagless ref never reads a tagged pool, and a tagged one never
          falls back to the untagged pool.
        - It is slot 0 of every mutating interaction, which is what satisfies
          the ``ref_slots`` law for the VOID ones.
        - The lookup runs against whichever Context is in force where the ref
          sits, so a ``PoolRef`` inside a dispatched body reads the worker
          process's own Context, not the parent's.

    Yields:
        The bound ``WorkerPool``. NULL when nothing is bound at that tag.

    Example:
        gpu = mp.Executor(PoolRef("gpu"))
        mp.pool(name="cells", tags=("gpu",), body=nu.let(lambda w: gpu.stop(w), w=gpu.launch()))
    """

    fabric = WorkerPool
