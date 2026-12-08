"""The process terms: one host atom per ``Process`` method, its first child the process slot.

A read is a ``ScalarQuery`` over the slot, a change a ``Command`` that
mutates it, so the effect analysis orders a ``chdir`` before the reads after
it and never folds a read as pure.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.factory import host
from nu.lang import Command


if TYPE_CHECKING:
    from pathlib import PurePath

    from .fabric import Process


__all__ = [
    "Absolute",
    "Chdir",
    "Environ",
    "Expanduser",
    "Getcwd",
    "Getenv",
    "Getpid",
    "Gettempdir",
    "Putenv",
    "Unsetenv",
]

_WRITES = frozenset({0})


# --- reads ------------------------------------------------------------------


@host
def Getcwd(process: Process) -> str:  # noqa: N802
    """The process's working directory."""
    return process.getcwd()


@host
def Getenv(process: Process, key: str, default: object = None) -> object:  # noqa: N802
    """The process's variable ``key``, or ``default``."""
    return process.getenv(key, default)


@host
def Environ(process: Process) -> dict[str, str]:  # noqa: N802
    """The process's environment, a copy."""
    return process.environ()


@host
def Getpid(process: Process) -> int:  # noqa: N802
    """The process id."""
    return process.getpid()


@host
def Gettempdir(process: Process) -> str:  # noqa: N802
    """The process's temp dir."""
    return process.gettempdir()


@host
def Expanduser(process: Process, path: str | PurePath) -> PurePath:  # noqa: N802
    """``path`` with a leading ``~`` expanded."""
    return process.expanduser(path)


@host
def Absolute(process: Process, path: str | PurePath) -> PurePath:  # noqa: N802
    """``path`` made absolute against the working directory."""
    return process.absolute(path)


# --- changes ----------------------------------------------------------------


@host(base=Command, mutates=_WRITES)
def Chdir(process: Process, path: str | PurePath) -> None:  # noqa: N802
    """Change the process's working directory."""
    process.chdir(path)


@host(base=Command, mutates=_WRITES)
def Putenv(process: Process, key: str, value: str) -> None:  # noqa: N802
    """Set a variable in the process's environment."""
    process.putenv(key, value)


@host(base=Command, mutates=_WRITES)
def Unsetenv(process: Process, key: str) -> None:  # noqa: N802
    """Remove a variable from the process's environment."""
    process.unsetenv(key)
