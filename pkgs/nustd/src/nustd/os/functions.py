"""``nustd.os``'s functions, named and shaped like Python's ``os`` ones, each a term on the process slot."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import UNSET, Unset

from .interactions import Chdir, Environ, Getcwd, Getenv, Getpid, Putenv, Unsetenv
from .refs import PROCESS


if TYPE_CHECKING:
    from nu.forms import Dict, Int, Str
    from nu.lang import Nu, StrArg
    from nustd.pathlib import PathLikeArg


__all__ = ["chdir", "environ", "getcwd", "getenv", "getpid", "putenv", "unsetenv"]


def getcwd() -> Str:
    """The working directory: ``os.getcwd()``.

    Example:
        >>> isinstance(nu.run(nustd.os.getcwd())[0], str)
        True
    """
    from nu.forms import Str

    return Str(Getcwd(PROCESS))


def chdir(path: PathLikeArg) -> Nu:
    """Make ``path`` the working directory: ``os.chdir(path)``. A relative one is taken from the current."""
    return Chdir(PROCESS, path)


def getenv(key: StrArg, default: object | Unset = UNSET) -> Nu:
    """The environment variable ``key``, or ``default`` (None when not given) when unset: ``os.getenv``.

    Untyped, as the default may be anything: wrap it, ``nu.Str(nustd.os.getenv("HOME"))``.
    """
    if default is UNSET:
        return Getenv(PROCESS, key)
    return Getenv(PROCESS, key, default)


def putenv(key: StrArg, value: StrArg) -> Nu:
    """Set the environment variable ``key`` to ``value``, in ``os.environ`` too."""
    return Putenv(PROCESS, key, value)


def unsetenv(key: StrArg) -> Nu:
    """Remove the environment variable ``key``; one not set is left as it is."""
    return Unsetenv(PROCESS, key)


def environ() -> Dict:
    """The whole environment, a ``dict`` copy: ``dict(os.environ)``."""
    from nu.forms import Dict

    return Dict(Environ(PROCESS))


def getpid() -> Int:
    """The process id: ``os.getpid()``."""
    from nu.forms import Int

    return Int(Getpid(PROCESS))
