"""``PoolRef``: the fabric ref that resolves the ``WorkerPool`` bound on ctx.

An ``ExecutorRef`` naming ``WorkerPool``: ``PoolRef()`` reads the untagged
pool, ``PoolRef("gpu")`` the one a ``pool(..., tags=("gpu",))`` bound, so two
pools can live in one scope. The tag is a config child after the fabric
type, so it can be computed (``PoolRef(Cfg.pool_tag)``).

It also carries the fluent form of every op, delegating to ``mp.Executor``
over this ref: ``PoolRef().launch()`` and ``mp.Executor().launch()`` build
the same term. Kept while nuspace uses them; new code uses the facade or
the module ops.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nustd.executor.refs import ExecutorRef

from .resources import WorkerPool


if TYPE_CHECKING:
    import nu
    from nu.lang import Bracket, Nu

    from .facade import Executor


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
        pool = PoolRef()
        mp.pool(name="cells", body=nu.let(lambda w: pool.stop(w), w=pool.launch()))
    """

    fabric = WorkerPool

    def _facade(self) -> Executor:
        from .facade import Executor

        return Executor(self)

    def launch(self, init: Bracket | Nu | None = None) -> nu.Dict:
        """Hand out a worker; yields its handle."""
        return self._facade().launch(init)

    def workers(self) -> nu.Iterator:
        """Every live worker handle."""
        return self._facade().workers()

    def teleport(self, body: object, worker: object = None, /, **args: object) -> Nu:
        """Run ``body`` at ``worker``, yield its value."""
        return self._facade().teleport(body, worker, **args)

    def dispatch(self, body: object, worker: object = None, /, **args: object) -> nu.Dict:
        """Run ``body`` as a task on ``worker`` (one of its own when None); yields its handle."""
        return self._facade().dispatch(body, worker, **args)

    def revoke(self, task: object) -> nu.Bool:
        """Drop a pending task; yields whether it was."""
        return self._facade().revoke(task)

    def interrupt(self, target: object) -> Nu:
        """Set the task's interrupt flag (every task's on a worker)."""
        return self._facade().interrupt(target)

    def cancel(self, target: object) -> Nu:
        """Raise into the body; SIGINT on a worker."""
        return self._facade().cancel(target)

    def stop(self, target: object, grace: object = None) -> nu.Object:
        """End gracefully within ``grace``; yields the Status."""
        return self._facade().stop(target, grace)

    def kill(self, target: object) -> Nu:
        """SIGKILL the worker's group."""
        return self._facade().kill(target)

    def status(self, target: object) -> nu.Object:
        """The task's or worker's Status."""
        return self._facade().status(target)

    def wait(self, target: object, timeout: object = None) -> nu.Object:
        """Wait until ended, at most ``timeout``; yields the Status."""
        return self._facade().wait(target, timeout)
