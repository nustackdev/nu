"""The process fabric: what a tree reads and changes of the process it runs in.

``Process`` is the real one: each method is the ``os`` call it names, on this
process. ``FakeProcess`` holds its own working directory, environment, pid
and temp dir, for a test or a tree that must not touch the real process. Bind
it with ``nu.Provide(FakeProcess, kwargs={...}, body=...)``: it binds where
``Process`` is looked up.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, ClassVar

from nu.context import Fabric


if TYPE_CHECKING:
    from collections.abc import Mapping


__all__ = ["FakeProcess", "Process"]


class Process(Fabric):
    """The process a tree runs in: its working directory, environment, pid and temp dir.

    Notes:
        - Nothing need bind it: an unbound read is this process. In a pool
          worker that is the worker's own process.
        - ``putenv`` and ``unsetenv`` change ``os.environ``, so the
          process and its children see the change, unlike Python's
          ``os.putenv`` alone.
    """

    def getcwd(self) -> str:
        """The working directory."""
        return os.getcwd()  # noqa: PTH109 - os itself, which this fabric names

    def chdir(self, path: str | os.PathLike[str]) -> None:
        """Make ``path`` the working directory."""
        os.chdir(path)

    def getenv(self, key: str, default: object = None) -> object:
        """The variable ``key``, or ``default`` when unset."""
        return os.environ.get(key, default)

    def putenv(self, key: str, value: str) -> None:
        """Set the variable ``key`` to ``value``."""
        os.environ[key] = value

    def unsetenv(self, key: str) -> None:
        """Remove the variable ``key``, if set."""
        os.environ.pop(key, None)

    def environ(self) -> dict[str, str]:
        """The environment, a copy."""
        return dict(os.environ)

    def getpid(self) -> int:
        """The process id."""
        return os.getpid()

    def gettempdir(self) -> str:
        """The temp dir."""
        return tempfile.gettempdir()

    def home(self) -> str:
        """The home directory."""
        return str(Path.home())

    # --- paths that depend on the process ------------------------------------

    def expanduser(self, path: str | PurePath) -> PurePath:
        """``path`` with a leading ``~`` replaced by the home directory; others as they are."""
        p = PurePath(path)
        if not p.parts or p.parts[0] != "~":
            return p
        return PurePath(self.home(), *p.parts[1:])

    def absolute(self, path: str | PurePath) -> PurePath:
        """``path`` made absolute against the working directory, never resolved."""
        p = PurePath(path)
        return p if p.is_absolute() else PurePath(self.getcwd(), p)


class FakeProcess(Process):
    """A process of its own: a working directory, environment, pid and temp dir it holds.

    Args:
        cwd: the working directory.
        env: the environment; copied, so changes never reach the caller's.
        pid: what ``getpid`` yields.
        tmp: what ``gettempdir`` yields.

    Notes:
        - ``home`` is ``env["HOME"]``, as ``Path.home`` reads it on POSIX.
    """

    _nu_bind_as: ClassVar[type] = Process

    def __init__(
        self,
        cwd: str = "/",
        env: Mapping[str, str] | None = None,
        pid: int = 1,
        tmp: str = "/tmp",  # noqa: S108 - a fake's value, never opened
    ) -> None:
        self.cwd = cwd
        self.env = dict(env or {})
        self.pid = pid
        self.tmp = tmp

    def getcwd(self) -> str:
        """The working directory."""
        return self.cwd

    def chdir(self, path: str | os.PathLike[str]) -> None:
        """Make ``path`` the working directory."""
        self.cwd = str(self.absolute(os.fspath(path)))

    def getenv(self, key: str, default: object = None) -> object:
        """The variable ``key``, or ``default`` when unset."""
        return self.env.get(key, default)

    def putenv(self, key: str, value: str) -> None:
        """Set the variable ``key`` to ``value``."""
        self.env[key] = value

    def unsetenv(self, key: str) -> None:
        """Remove the variable ``key``, if set."""
        self.env.pop(key, None)

    def environ(self) -> dict[str, str]:
        """The environment, a copy."""
        return dict(self.env)

    def getpid(self) -> int:
        """The process id."""
        return self.pid

    def gettempdir(self) -> str:
        """The temp dir."""
        return self.tmp

    def home(self) -> str:
        """The home directory."""
        return self.env["HOME"]
