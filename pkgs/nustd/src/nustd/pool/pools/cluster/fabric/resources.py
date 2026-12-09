"""``RayCluster``: the Ray connection the cluster pool runs in.

``RayCluster`` connects to (or starts) a Ray cluster and tears down its own
init on cleanup, once no other ``RayCluster`` in the process still uses it.
``ActorPool`` (``nustd.pool.pools.cluster.fabric``) runs inside it.
"""

from __future__ import annotations

import contextlib
import threading
from typing import TYPE_CHECKING

from nu.context import Fabric


if TYPE_CHECKING:
    from nu.lang.runtime import Context


__all__ = ["RayCluster"]


# The Ray init the RayClusters of this process brought up (its session and
# job id) and how many of them still use it: the last to close shuts it down.
_lock = threading.Lock()
_init: dict[str, object] = {"job": None, "users": 0}


def _job() -> object:
    import ray

    if not ray.is_initialized():
        return None
    from ray.runtime_context import get_runtime_context  # not ray's auto-init wrapper

    context = get_runtime_context()
    return (context.get_session_name(), context.get_job_id())


class RayCluster(Fabric):
    """A handle on a ray cluster; provisions the local ``ray.init`` if needed.

    On ``setup``: if ``ray.is_initialized()`` is already true (someone else
    already brought the cluster up), the cluster is used as-is and
    ``cleanup`` is a no-op. Otherwise ``ray.init(address, **kwargs)`` runs
    and ``cleanup`` calls ``ray.shutdown()``. Every ``RayCluster`` set up
    while that init is up shares it: Ray is shut down when the last of them
    closes, never under another one still open.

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
        self._joined: object = None  # the init this bracket counts itself in

    def setup(self, ctx: Context) -> None:
        """Bring ray up if not already; track ownership for teardown."""
        import ray

        with _lock:
            if ray.is_initialized():
                if _init["users"] and _init["job"] == _job():  # another RayCluster's: share it
                    _init["users"] += 1  # type: ignore[operator]
                    self._owns_init = True
                    self._joined = _init["job"]
                return
            ray.init(
                address=self.address,
                ignore_reinit_error=self.ignore_reinit_error,
                **self.init_kwargs,
            )
            _init.update(job=_job(), users=1)
            self._owns_init = True
            self._joined = _init["job"]

    def cleanup(self) -> None:
        """Shut ray down only if a RayCluster brought it up and this is the last one using it."""
        import ray

        if not self._owns_init:
            return
        self._owns_init = False
        with _lock:
            # That init is already gone (shut down by the user, maybe another up since).
            if not _init["users"] or _init["job"] != self._joined or _init["job"] != _job():
                return
            _init["users"] -= 1  # type: ignore[operator]
            if _init["users"]:
                return
            _init["job"] = None
            with contextlib.suppress(Exception):
                ray.shutdown()
