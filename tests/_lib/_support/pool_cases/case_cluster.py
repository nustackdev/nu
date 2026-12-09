"""cluster in the conformance suite: Ray actors, every capability but the sync runner.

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
the name of the machine it ran on. ``DropConnections`` is another: a network
blip made by the actor's own process. ``SlowExit`` is a carrier ctx whose
teardown takes a while without holding the actor's loop.
"""

from __future__ import annotations

import asyncio
import atexit
import contextlib
import logging
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

import nu
from nu.context import Provide
from nu.engine.structure import Declared
from nu.lang import ScalarAction, ScalarQuery
from nustd.pool.pools import cluster

from . import PoolCase


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = [
    "CASE",
    "DropConnections",
    "Hostname",
    "SlowExit",
    "ensure_ray",
    "ray_mode",
    "runtime_env",
    "shared_dir",
]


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


def _drop_connections(delay: float) -> None:
    time.sleep(delay)
    for fd in Path("/proc/self/fd").iterdir():
        try:
            sock = socket.socket(fileno=os.dup(int(fd.name)))
        except OSError:
            continue  # not a socket, or closed meanwhile
        with sock, contextlib.suppress(OSError):
            if sock.family in (socket.AF_INET, socket.AF_INET6) and sock.type == socket.SOCK_STREAM:
                sock.getpeername()  # raises on a listener: left alone
                sock.shutdown(socket.SHUT_RDWR)


class DropConnections(ScalarAction):
    """Shut down this process's established TCP connections once, ``delay`` seconds from now.

    A network blip (Linux only): the process lives on and Ray reconnects, yet
    every call in flight on the actor fails as unavailable. It happens on a
    thread, so the run that asked for it ends first. Async only.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, delay: object) -> None:
        super().__init__(delay)

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            delay = float(await children[0](rt))
            threading.Thread(target=_drop_connections, args=(delay,), daemon=True).start()

        return athunk


class SlowExit(nu.Fabric):
    """A carrier ctx whose async teardown takes ``seconds``, then writes ``path``.

    The actor's loop stays free meanwhile, so its other calls answer.
    """

    def __init__(self, path: str, seconds: float) -> None:
        self.path = path
        self.seconds = seconds

    async def acleanup(self) -> None:
        """Wait, then leave the mark."""
        await asyncio.sleep(self.seconds)
        Path(self.path).write_text("torn down")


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
            _client_init(ray)
    except Exception as exc:
        _started["error"] = f"Ray did not come up ({mode}): {exc}"
        return False, str(_started["error"])
    _started["mode"] = mode
    atexit.register(ray.shutdown)
    return True, ""


# How many times a tier B process tries to open its Ray Client session.
SESSION_TRIES = 5


def session_failed(exc: BaseException) -> bool:
    """The cluster's client server could not start a session for this client.

    The client proxy forks one server per session; now and then (about one
    in eight on red, ray 2.55.1) the forked child dies in gRPC before it
    starts ("Check failed" in ``ray_client_server.err``), and the client
    gets this after about 40 s. The cluster's, not the test's: try again.
    """
    return isinstance(exc, ConnectionError) and "Initialization failure from server" in str(exc)


def _client_init(ray: object) -> None:
    for attempt in range(SESSION_TRIES):
        try:
            ray.init(  # type: ignore[attr-defined]
                address=os.environ.get("NU_TEST_RAY_ADDRESS", _DEFAULT_ADDRESS),
                runtime_env=runtime_env(),
                logging_level=logging.WARNING,
            )
        except Exception as exc:
            if not session_failed(exc) or attempt == SESSION_TRIES - 1:
                raise
            with contextlib.suppress(Exception):
                ray.shutdown()  # type: ignore[attr-defined]
            continue
        return


def shared_dir(name: str) -> Path:
    """A fresh directory for one tier B test that every node reaches and the daemons can write.

    Under ``NU_TEST_RAY_SHARED`` (the worktree's ``.nu-ray-shared`` by
    default, which must sit on the grid): group-writable, set-group-id, in
    the group of its parent, so files the actors write there (as the
    daemons' user, in that group) stay readable and removable here.
    """
    default = Path(__file__).resolve().parents[4] / ".nu-ray-shared"
    root = Path(os.environ.get("NU_TEST_RAY_SHARED", default))
    root.mkdir(exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix=f"{name[:40]}-", dir=root))
    for one in (root, path):
        with contextlib.suppress(OSError):
            os.chown(one, -1, one.parent.stat().st_gid)
            one.chmod(0o2770)
    return path


def _on_ray(body: object) -> object:
    """Under tier B, ``body`` inside ``RayCluster`` so handles carry the client address."""
    if ray_mode() != "cluster":
        return body
    address = os.environ.get("NU_TEST_RAY_ADDRESS", _DEFAULT_ADDRESS)
    return Provide(cluster.RayCluster, kwargs={"address": address}, body=body)


CASE = PoolCase(
    kind="cluster",
    module=cluster,
    provide=lambda body, **knobs: _on_ray(cluster.pool(name="conf", grace=2.0, body=body, **knobs)),
    available=ensure_ray,
    marks=(pytest.mark.ray,),
)
