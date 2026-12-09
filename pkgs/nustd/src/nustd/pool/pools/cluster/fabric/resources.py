"""``RayCluster``: the Ray connection the cluster pool runs in.

``RayCluster`` connects to (or starts) a Ray cluster and tears down its own
init on cleanup, once no other ``RayCluster`` in the process still uses it.
``ActorPool`` (``nustd.pool.pools.cluster.fabric``) runs inside it.
"""

from __future__ import annotations

import contextlib
import os
import threading
from typing import TYPE_CHECKING

from nu.context import Fabric


if TYPE_CHECKING:
    from nu.lang.runtime import Context


__all__ = ["RayCluster"]


# Ray's worker SIGKILLs its direct children as it exits. Off on the cluster
# pool's actors, so an mp pool nested in one still reaps its bodies'
# subprocesses when the actor is killed; a value the user set (job env or
# the driver's own environment) is kept. In a runtime env of the actor's own
# it costs Ray's prestarted workers (the job's runtime env costs them for
# every task and actor of the job): a local Ray a RayCluster starts gets it
# as a system config instead, for the whole cluster.
_CHILD_KILL = "RAY_kill_child_processes_on_worker_exit"
_CHILD_KILL_CONFIG = "kill_child_processes_on_worker_exit"


# The Ray init the RayClusters of this process brought up (its session and
# job id) and how many of them still use it: the last to close shuts it down.
_lock = threading.Lock()
_init: dict[str, object] = {"job": None, "users": 0, "child_kill_off": False}


def _job() -> object:
    import ray

    if not ray.is_initialized():
        return None
    from ray.runtime_context import get_runtime_context  # not ray's auto-init wrapper

    context = get_runtime_context()
    return (context.get_session_name(), context.get_job_id())


def _child_kill_off() -> bool:
    """True when this process's Ray is a local one a RayCluster started with child kill off."""
    if not _init["child_kill_off"] or _init["job"] is None:
        return False
    with contextlib.suppress(Exception):
        return _init["job"] == _job()
    return False


class RayCluster(Fabric):
    """A handle on a ray cluster; provisions the local ``ray.init`` if needed.

    On ``setup``: if ``ray.is_initialized()`` is already true (someone else
    already brought the cluster up), the cluster is used as-is and
    ``cleanup`` is a no-op. Otherwise ``ray.init(address, **kwargs)`` runs
    and ``cleanup`` calls ``ray.shutdown()``. A local Ray it starts
    (``address="local"``) gets Ray's ``kill_child_processes_on_worker_exit``
    system config off, merged into a ``_system_config`` given (a value set
    there or as ``RAY_kill_child_processes_on_worker_exit`` in this
    process's environment is kept): the cluster pool's actors need it off
    (see ``ActorPool``), and this way they need no runtime env of their own
    and launch on Ray's prestarted workers. Every ``RayCluster`` set up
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
            kwargs = dict(self.init_kwargs)
            off = self.address == "local" and _CHILD_KILL not in os.environ
            if off:
                config = dict(kwargs.get("_system_config") or {})  # type: ignore[call-overload]
                config.setdefault(_CHILD_KILL_CONFIG, False)
                kwargs["_system_config"] = config
                off = config[_CHILD_KILL_CONFIG] is False
            ray.init(address=self.address, ignore_reinit_error=self.ignore_reinit_error, **kwargs)
            _init.update(job=_job(), users=1, child_kill_off=off)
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
            _init.update(job=None, child_kill_off=False)
            with contextlib.suppress(Exception):
                ray.shutdown()
