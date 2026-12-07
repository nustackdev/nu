"""Reflection atoms: Python's introspection builtins.

Maps Python's builtins that inspect a value's type, identity, or shape onto Nu
ScalarQueries. Pure compute; no Context effect of their own.

Builtins covered (Python -> Nu):
- type / class: ``type`` -> ``Type``, ``isinstance`` -> ``IsInstance``,
  ``issubclass`` -> ``IsSubclass``, ``callable`` -> ``IsCallable``
- identity / value: ``id`` -> ``Id``, ``hash`` -> ``Hash``
- namespace: ``dir`` -> ``Dir``, ``vars`` -> ``Vars``

Sorts: all ScalarQuery (Q). ``Type``, ``IsCallable``, ``Id``, ``Hash``, ``Dir``
and ``Vars`` are unary. ``IsInstance`` and ``IsSubclass`` are binary (value,
class). ``Dir`` and ``Vars`` yield a collection but are scalar builders (one
list / dict), not streams.

Each atom defines ``compile`` (sync hot path) and ``acompile`` (async hot
path). Both return a thunk ``(rt) -> value`` (sync) or ``(rt) -> awaitable``
(async) that captures the precompiled child thunks, so recursion skips the
``Runtime.eval`` / ``Runtime.aeval`` dispatch hop per child.

OOP descriptors (``super``, ``object``, ``property``, ``classmethod``,
``staticmethod``, ``memoryview``) are not in this pass. They go to extensions
later, once the OOP descriptor surface is designed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import ScalarQuery


if TYPE_CHECKING:
    from collections.abc import Callable as PyCallable

    from nu.lang.runtime import Runtime

__all__ = [
    "Dir",
    "Hash",
    "Id",
    "IsCallable",
    "IsInstance",
    "IsSubclass",
    "Type",
    "Vars",
]


class Type(ScalarQuery):
    """The type of its one child (``type``).

    Args:
        value: the value to inspect.

    Yields:
        The value's type.

    Example:
        >>> nu.run(nu.Type(5))[0]
        <class 'int'>
    """

    def _compile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        def thunk(rt: Runtime) -> object:
            v = only(rt)
            return type(v)

        return thunk

    def _acompile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        async def athunk(rt: Runtime) -> object:
            v = await only(rt)
            return type(v)

        return athunk


class IsInstance(ScalarQuery):
    """Whether the first child is an instance of the second (``isinstance``).

    Args:
        value: the value to check.
        klass: the type, or tuple of types, to check against.

    Yields:
        True or False.

    Example:
        >>> nu.run(nu.IsInstance(5, int))[0]
        True
    """

    def _compile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        value, klass = children

        def thunk(rt: Runtime) -> object:
            v = value(rt)
            k = klass(rt)
            return isinstance(v, k)

        return thunk

    def _acompile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        value, klass = children

        async def athunk(rt: Runtime) -> object:
            v = await value(rt)
            k = await klass(rt)
            return isinstance(v, k)

        return athunk


class IsSubclass(ScalarQuery):
    """Whether the first child is a subclass of the second (``issubclass``).

    Args:
        cls: the class to check.
        klass: the type, or tuple of types, to check against.

    Yields:
        True or False.

    Example:
        >>> nu.run(nu.IsSubclass(bool, int))[0]
        True
    """

    def _compile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        cls, klass = children

        def thunk(rt: Runtime) -> object:
            c = cls(rt)
            k = klass(rt)
            return issubclass(c, k)

        return thunk

    def _acompile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        cls, klass = children

        async def athunk(rt: Runtime) -> object:
            c = await cls(rt)
            k = await klass(rt)
            return issubclass(c, k)

        return athunk


class IsCallable(ScalarQuery):
    """Whether its one child appears callable (``callable``).

    Args:
        value: the value to check.

    Notes:
        - A true result is not a guarantee: an object can define ``__call__``
          and still fail when actually called, same as Python's ``callable``.

    Yields:
        True or False.

    Example:
        >>> nu.run(nu.IsCallable(len))[0]
        True
    """

    def _compile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        def thunk(rt: Runtime) -> object:
            v = only(rt)
            return callable(v)

        return thunk

    def _acompile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        async def athunk(rt: Runtime) -> object:
            v = await only(rt)
            return callable(v)

        return athunk


class Id(ScalarQuery):
    """The identity of its one child (``id``).

    Args:
        value: the value to inspect.

    Notes:
        - In CPython the identity is the object's memory address for its
          lifetime, so it's only meaningful while the object stays alive.

    Yields:
        An integer unique to the object for its lifetime.

    Example:
        >>> nu.run(nu.Id(5))[0] == id(5)
        True
    """

    def _compile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        def thunk(rt: Runtime) -> object:
            v = only(rt)
            return id(v)

        return thunk

    def _acompile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        async def athunk(rt: Runtime) -> object:
            v = await only(rt)
            return id(v)

        return athunk


class Hash(ScalarQuery):
    """The hash of its one child (``hash``).

    Args:
        value: the value to inspect.

    Notes:
        - Only hashable values work. An unhashable child raises, same as
          Python's ``hash``.

    Yields:
        An integer.

    Example:
        >>> nu.run(nu.Hash("abc"))[0] == hash("abc")
        True
    """

    def _compile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        def thunk(rt: Runtime) -> object:
            v = only(rt)
            return hash(v)

        return thunk

    def _acompile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        async def athunk(rt: Runtime) -> object:
            v = await only(rt)
            return hash(v)

        return athunk


class Dir(ScalarQuery):
    """The sorted attribute-name list of its one child (``dir``).

    Args:
        value: the value to inspect.

    Yields:
        A sorted list of attribute names.

    Example:
        >>> nu.run(nu.Dir(True))[0][:3]
        ['__abs__', '__add__', '__and__']
    """

    def _compile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        def thunk(rt: Runtime) -> object:
            v = only(rt)
            return dir(v)

        return thunk

    def _acompile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        async def athunk(rt: Runtime) -> object:
            v = await only(rt)
            return dir(v)

        return athunk


class Vars(ScalarQuery):
    """The ``__dict__`` of its one child (``vars``).

    Args:
        value: the value to inspect.

    Notes:
        - Objects with no ``__dict__`` (most builtins, ``__slots__``-only
          classes) raise, same as Python's ``vars``.

    Yields:
        A dict.

    Example:
        >>> class Point:
        ...     def __init__(self, x, y):
        ...         self.x = x
        ...         self.y = y
        >>> nu.run(nu.Vars(Point(1, 2)))[0]
        {'x': 1, 'y': 2}
    """

    def _compile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        def thunk(rt: Runtime) -> object:
            v = only(rt)
            return vars(v)

        return thunk

    def _acompile(self, nid: int, children: tuple[PyCallable, ...]) -> PyCallable:
        (only,) = children

        async def athunk(rt: Runtime) -> object:
            v = await only(rt)
            return vars(v)

        return athunk
