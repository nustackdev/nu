"""The process interactions: each runs one ``Process`` method on the process slot.

Every one takes the slot as its first child. A read is a ``ScalarQuery``, a
change a ``Command`` that mutates the slot, so the effect analysis orders a
``chdir`` before the reads after it and never folds a read as pure. Each is a
quick call on the process, made in place on either path.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from nu.engine.structure import Declared
from nu.lang import Command, ScalarQuery
from nu.lang.sentinels import UNSET


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = [
    "Absolute",
    "Chdir",
    "Environ",
    "Expanduser",
    "Getcwd",
    "Getenv",
    "Getpid",
    "Putenv",
    "Unsetenv",
]


class _ProcessRead(ScalarQuery):
    """A read of the process: ``process.<method>(*values)``, its children's values in order."""

    method: ClassVar[str]

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        process, *args = children
        name = self.method

        def thunk(rt: Runtime) -> object:
            return getattr(process(rt), name)(*(a(rt) for a in args))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        process, *args = children
        name = self.method

        async def athunk(rt: Runtime) -> object:
            p = await process(rt)
            return getattr(p, name)(*[await a(rt) for a in args])

        return athunk


class _ProcessChange(Command):
    """A change to the process: ``process.<method>(*values)``, a write to the slot."""

    method: ClassVar[str]
    _mutates = Declared(value=frozenset({0}), name="mutates")

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        process, *args = children
        name = self.method

        def thunk(rt: Runtime) -> None:
            getattr(process(rt), name)(*(a(rt) for a in args))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        process, *args = children
        name = self.method

        async def athunk(rt: Runtime) -> None:
            p = await process(rt)
            getattr(p, name)(*[await a(rt) for a in args])

        return athunk


# --- reads ------------------------------------------------------------------


class Getcwd(_ProcessRead):
    """The working directory.

    Args:
        process: the process slot, ``PROCESS``.

    Yields:
        A ``str``.
    """

    method = "getcwd"

    def __init__(self, process: object) -> None:
        super().__init__(process)


class Getenv(_ProcessRead):
    """An environment variable, or a default when it is not set.

    Args:
        process: the process slot, ``PROCESS``.
        key: the variable's name.
        default: what an unset variable yields. Left out, None.

    Yields:
        The variable's ``str``, or the default.
    """

    method = "getenv"

    def __init__(self, process: object, key: object, default: object = UNSET) -> None:
        if default is UNSET:
            super().__init__(process, key)
        else:
            super().__init__(process, key, default)


class Environ(_ProcessRead):
    """The whole environment.

    Args:
        process: the process slot, ``PROCESS``.

    Yields:
        A ``dict`` copy: changing it changes nothing.
    """

    method = "environ"

    def __init__(self, process: object) -> None:
        super().__init__(process)


class Getpid(_ProcessRead):
    """The process id.

    Args:
        process: the process slot, ``PROCESS``.

    Yields:
        An ``int``.
    """

    method = "getpid"

    def __init__(self, process: object) -> None:
        super().__init__(process)


class Expanduser(_ProcessRead):
    """A path with a leading ``~`` replaced by the process's home directory.

    Args:
        process: the process slot, ``PROCESS``.
        path: a ``str`` or path; one without a leading ``~`` comes back as it is.

    Yields:
        A ``PurePath``.
    """

    method = "expanduser"

    def __init__(self, process: object, path: object) -> None:
        super().__init__(process, path)


class Absolute(_ProcessRead):
    """A path made absolute against the process's working directory, never resolved.

    Args:
        process: the process slot, ``PROCESS``.
        path: a ``str`` or path; an absolute one comes back as it is.

    Yields:
        A ``PurePath``.
    """

    method = "absolute"

    def __init__(self, process: object, path: object) -> None:
        super().__init__(process, path)


# --- changes ----------------------------------------------------------------


class Chdir(_ProcessChange):
    """Make a path the working directory; a relative one is taken from the current.

    Args:
        process: the process slot, ``PROCESS``.
        path: the new working directory.
    """

    method = "chdir"

    def __init__(self, process: object, path: object) -> None:
        super().__init__(process, path)


class Putenv(_ProcessChange):
    """Set an environment variable.

    Args:
        process: the process slot, ``PROCESS``.
        key: the variable's name.
        value: its ``str`` value.
    """

    method = "putenv"

    def __init__(self, process: object, key: object, value: object) -> None:
        super().__init__(process, key, value)


class Unsetenv(_ProcessChange):
    """Remove an environment variable; one not set is left as it is.

    Args:
        process: the process slot, ``PROCESS``.
        key: the variable's name.
    """

    method = "unsetenv"

    def __init__(self, process: object, key: object) -> None:
        super().__init__(process, key)
