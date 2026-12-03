"""``nustd.cluster`` in the conformance suite: Ray actors, every capability but the sync runner.

Ray is brought up once per test process, by ``ensure_ray``, and only when
``NU_TEST_RAY`` asks for it; otherwise every cluster test skips with the
reason:

- ``NU_TEST_RAY=local`` (tier A): a private single-node Ray started here
  (``address="local"`` with its own temp dir), so it never touches the
  ``ark`` daemon's ``/tmp/ray``.
- ``NU_TEST_RAY=cluster`` (tier B): the live cluster on red and blue, over
  Ray Client (``NU_TEST_RAY_ADDRESS``, ``ray://10.0.0.1:10001`` by
  default). The actors run this test process's own interpreter, named by
  its grid-absolute path, so run from the grid path of a worktree whose
  venv has the daemons' Ray (2.55.1, with the ``client`` extra).

Either way the actors get this process's ``sys.path`` as ``PYTHONPATH``, so
the module-level bodies in ``_support`` import there by reference.
``Hostname`` is one more such body, for the cluster's own tests: it yields
the name of the machine it ran on.
"""

from __future__ import annotations

import atexit
import logging
import os
import socket
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from nu.context import Provide
from nu.lang import ScalarQuery
from nustd import cluster

from . import ExecutorCase


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["CASE", "Hostname", "ensure_ray", "ray_mode", "runtime_env"]


class Hostname(ScalarQuery):
    """The name of the machine the body runs on."""

    def __init__(self) -> None:
        super().__init__()

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return socket.gethostname()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return socket.gethostname()

        return athunk


_DEFAULT_ADDRESS = "ray://10.0.0.1:10001"
_started: dict[str, object] = {}


def ray_mode() -> str:
    """``"local"``, ``"cluster"``, or ``""`` when Ray tests are off."""
    mode = os.environ.get("NU_TEST_RAY", "").strip().lower()
    return mode if mode in ("local", "cluster") else ""


def runtime_env() -> dict[str, object]:
    paths = [p for p in sys.path if p and Path(p).is_dir()]
    # No bytecode: under tier B the actors run as the daemons' user and would
    # leave caches in the worktree that its owner cannot remove.
    env_vars = {"PYTHONPATH": os.pathsep.join(paths), "PYTHONDONTWRITEBYTECODE": "1"}
    env: dict[str, object] = {"env_vars": env_vars}
    if ray_mode() == "cluster":
        # The interpreter by the path it was started with: a venv's python is
        # a link, and only that path finds the venv's site-packages.
        env["py_executable"] = str(Path(sys.executable).absolute())
    return env


def ensure_ray(want: str | None = None) -> tuple[bool, str]:
    """Bring Ray up for this process once; ``(ok, reason)``.

    Args:
        want: the mode a test needs (``"cluster"`` for tier B); None takes
            whichever ``NU_TEST_RAY`` names.
    """
    mode = ray_mode()
    if not mode:
        return False, "Ray tests need NU_TEST_RAY=local (tier A) or NU_TEST_RAY=cluster (tier B)"
    if want is not None and mode != want:
        return False, f"needs NU_TEST_RAY={want}, this run is {mode}"
    try:
        import ray
    except ImportError:
        return False, "ray is not installed"
    if "error" in _started:
        return False, str(_started["error"])
    if ray.is_initialized():
        return True, ""
    try:
        if mode == "local":
            temp = tempfile.mkdtemp(prefix="nuray-", dir="/tmp")
            ray.init(
                address="local",
                _temp_dir=temp,
                include_dashboard=False,
                num_cpus=8,
                runtime_env=runtime_env(),
                logging_level=logging.WARNING,
            )
        else:
            ray.init(
                address=os.environ.get("NU_TEST_RAY_ADDRESS", _DEFAULT_ADDRESS),
                runtime_env=runtime_env(),
                logging_level=logging.WARNING,
            )
    except Exception as exc:
        _started["error"] = f"Ray did not come up ({mode}): {exc}"
        return False, str(_started["error"])
    _started["mode"] = mode
    atexit.register(ray.shutdown)
    return True, ""


def _on_ray(body: object) -> object:
    """Under tier B, ``body`` inside ``RayCluster`` so handles carry the client address."""
    if ray_mode() != "cluster":
        return body
    address = os.environ.get("NU_TEST_RAY_ADDRESS", _DEFAULT_ADDRESS)
    return Provide(cluster.RayCluster, kwargs={"address": address}, body=body)


CASE = ExecutorCase(
    kind="cluster",
    provide=lambda body: _on_ray(cluster.pool(name="conf", grace=2.0, body=body)),
    facade=cluster.Executor,
    runners=("async",),
    pending=None,
    available=ensure_ray,
    marks=(pytest.mark.ray,),
)
