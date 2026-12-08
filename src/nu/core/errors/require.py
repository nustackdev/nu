"""Require: a value, or a raise when a condition does not hold.

``Raise``, ``Reject`` and ``Ensure`` are flows, so none of them can sit where a
value goes. A read that must refuse (the title of a plane that is not there,
say) yields through ``Require`` instead: the query form of ``Ensure``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import ScalarQuery

from .raise_ import _exc_class, _raise_as_is, message


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang import Nu
    from nu.lang.runtime import Runtime


__all__ = ["Require"]


class Require(ScalarQuery):
    """``value`` when ``cond`` holds, else raise ``exc_cls`` with ``msg``.

    ``value`` is read only when ``cond`` holds, ``msg`` only when it does not.

    Args:
        cond: what must hold. NULL reads as not holding.
        value: what it yields when it does, any term.
        *msg: the message, in parts, any of them a term. Each part is
            ``str()``-ed and the parts are joined with nothing between them.
        exc_cls: the exception class, or a Nu yielding one.

    Example:
        >>> nu.run(nu.Require(nu.Int(2) > 1, nu.Int(7), "never"))[0]
        7
        >>> nu.run(nu.Require(nu.Int(2) > 3, nu.Int(7), "two is not above ", 3, exc_cls=ValueError))
        Traceback (most recent call last):
            ...
        ValueError: two is not above 3
    """

    def __init__(
        self,
        cond: object,
        value: object,
        *msg: object,
        exc_cls: type[BaseException] | Nu = RuntimeError,
    ) -> None:
        super().__init__(cond, value, message(*msg), exc_cls)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        cond, value, msg, exc_cls = children

        def thunk(rt: Runtime) -> object:
            if cond(rt):
                return value(rt)
            text = msg(rt)
            _raise_as_is(text)
            raise _exc_class(exc_cls(rt))(text)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        cond, value, msg, exc_cls = children

        async def athunk(rt: Runtime) -> object:
            if await cond(rt):
                return await value(rt)
            text = await msg(rt)
            _raise_as_is(text)
            raise _exc_class(await exc_cls(rt))(text)

        return athunk
