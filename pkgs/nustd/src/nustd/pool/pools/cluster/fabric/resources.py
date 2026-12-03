"""``RayCluster``: the Ray connection the cluster pool runs in.

``RayCluster`` connects to (or starts) a Ray cluster and tears down its own
init on cleanup. ``ActorPool`` (``nustd.pool.pools.cluster.fabric``) runs inside it.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

from nu.context import Fabric


if TYPE_CHECKING:
    from nu.lang.runtime import Context


__all__ = ["RayCluster"]


class RayCluster(Fabric):
    """A handle on a ray cluster; provisions the local ``ray.init`` if needed.

    On ``setup``: if ``ray.is_initialized()`` is already true (someone else
    already brought the cluster up), the cluster is used as-is and
    ``cleanup`` is a no-op. Otherwise ``ray.init(address, **kwargs)`` runs
    and ``cleanup`` calls ``ray.shutdown()``.

    Sync and async both supported: ``ray.init`` / ``ray.shutdown`` are
    blocking sync calls, so ``setup`` / ``cleanup`` carry the whole body and
    the base's ``asetup`` / ``acleanup`` call them. Either runner works.

    Typical use in the tree::

        Provide(RayCluster, kwargs={"address": "auto"},
            body=cluster.pool(name="cells", body=body),
        )

    Under Ray Client (``address="ray://host:10001"``) the cluster pool's
    handles carry that address, so ``status`` and ``kill`` by handle can
    connect from a fresh driver.
    """

    def __init__(
        self,
        address: str | None = "auto",
        *,
        ignore_reinit_error: bool = True,
        **init_kwargs: object,
    ) -> None:
        self.address = address
        self.ignore_reinit_error = ignore_reinit_error
        self.init_kwargs = init_kwargs
        self._owns_init = False

    def setup(self, ctx: Context) -> None:
        """Bring ray up if not already; track ownership for teardown."""
        import ray

        if ray.is_initialized():
            return
        ray.init(
            address=self.address,
            ignore_reinit_error=self.ignore_reinit_error,
            **self.init_kwargs,
        )
        self._owns_init = True

    def cleanup(self) -> None:
        """Shut ray down only if we brought it up."""
        import ray

        if self._owns_init:
            with contextlib.suppress(Exception):
                ray.shutdown()
            self._owns_init = False
