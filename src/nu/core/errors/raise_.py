"""Raise: raise an exception at run time.

Nu's Sort taxonomy has no bare "effect" sort. A Command must declare a
mutation (the ``command_has_write`` law), and raising touches no fabric --
so Raise sits in the Control seat instead. A Control is a Flow that composes
Commands under Query parameters; Raise takes two value parameters (the
message and the exception class) and no body slots. That leaves the sort
semantics clean:

- ``Sort.CONTROL`` is a subsort of ``Sort.FLOW``, so a ``Raise`` slots into
  any Flow body position (an ``IfDo`` body, a ``Sequential`` arm, ...).
- The param slots (slot 0, the msg; slot 1, the exception class) are
  yielding -- satisfies ``control_param_yielders``.
- No body slots, so ``flow_body_is_mutator`` is trivially satisfied.

Wire-up:

- ``exc_cls`` is a child: nothing reads it before the raise runs, so it can
  be computed like the message (an exception class picked by a lookup, say).
  A plain class is checked at construction, a computed one when it runs.
- ``msg`` is any Nu expression yielding a value (typically a str). A NULL
  message still raises, though the exception cannot render it as text.
- A ``msg`` that yields an exception, or the error a ``TryCatch`` catch
  reads, is raised as it is, Python's ``raise err``: a catch that only
  cleans up hands the very error on, its type and fields intact.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.engine.structure import Declared
from nu.lang import Control, Nu


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["Ensure", "Raise", "Reject", "raise_"]


class Raise(Control):
    """Raise ``exc_cls(msg)`` at run time.

    Args:
        msg: any Nu expression yielding a value (typically a str).
        exc_cls: the exception class to raise, or any Nu yielding one.

    Notes:
        - A leaf Control: children ``[msg, exc_cls]``, both param slots, no
          body slots, so ``flow_body_is_mutator`` is trivially satisfied.
        - ``exc_cls`` is a child, evaluated on every run: a plain class is
          checked here, a computed one when it runs.
        - A raise is never skipped.
        - ``msg`` yielding an exception, or a caught error, raises that
          exception itself; ``exc_cls`` is not used then.

    Yields:
        Never returns normally; raises ``exc_cls(msg)``, or the exception
        ``msg`` yields.

    Example:
        >>> try:
        ...     nu.run(nu.raise_(ValueError, "boom"))
        ... except ValueError as e:
        ...     print(e)
        boom

        A catch that cleans up, then hands the error on as it came:

        >>> try:
        ...     nu.run(nu.TryCatch(nu.Div(1, 0), catch=lambda err: nu.Raise(err)))
        ... except ZeroDivisionError as e:
        ...     print(type(e).__name__)
        ZeroDivisionError
    """

    _param_slots = Declared(value=frozenset({0, 1}), name="param_slots")

    def __init__(self, msg: Nu, *, exc_cls: type[BaseException] | Nu = RuntimeError) -> None:
        if not isinstance(exc_cls, Nu):
            _exc_class(exc_cls)
        super().__init__(msg, exc_cls)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        msg_t, exc_t = children

        def thunk(rt: Runtime) -> None:
            msg = msg_t(rt)
            _raise_as_is(msg)
            raise _exc_class(exc_t(rt))(msg)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        msg_t, exc_t = children

        async def athunk(rt: Runtime) -> None:
            msg = await msg_t(rt)
            _raise_as_is(msg)
            raise _exc_class(await exc_t(rt))(msg)

        return athunk


def _raise_as_is(msg: object) -> None:
    """Raise ``msg`` itself when it is an exception, or the one a caught error carries."""
    from nu.core.errors.policies import CaughtError

    if isinstance(msg, CaughtError):
        raise msg.exception
    if isinstance(msg, BaseException):
        raise msg


def _exc_class(value: object) -> type[BaseException]:
    """``value`` as the class a Raise raises.

    Raises:
        TypeError: ``value`` is not an exception class.
    """
    if not (isinstance(value, type) and issubclass(value, BaseException)):
        msg = f"Raise: exc_cls must be an exception class, got {value!r}"
        raise TypeError(msg)
    return value


def raise_(exc_cls: type[BaseException] | Nu, msg: object) -> Raise:
    """Build a ``Raise`` node. Wrap in ``IfDo`` to gate.

    Args:
        exc_cls: the exception type to raise, or any Nu yielding one.
        msg: any Nu expression yielding a value - a string literal, a
            ``Str(...)``, string concat, or a formatting host callable.
    """
    return Raise(msg, exc_cls=exc_cls)


def message(*parts: object) -> Nu:
    """One message term from ``parts``: each ``str()``-ed, joined with nothing between.

    Raises:
        TypeError: no parts.
    """
    from nu.core import ToStr
    from nu.forms import Str

    if not parts:
        error = "a check needs a message"
        raise TypeError(error)
    text = Str(ToStr(parts[0]))
    for part in parts[1:]:
        text = text + Str(ToStr(part))
    return text


def Reject(cond: object, *msg: object, exc_cls: type[BaseException] | Nu = RuntimeError) -> Nu:  # noqa: N802
    """Raise ``exc_cls`` with ``msg`` when ``cond`` holds, else nothing.

    The mirror of :func:`Ensure`: name what must not be. A flow; where a value
    goes, use :class:`~nu.core.errors.Require`.

    Args:
        cond: what must not hold; NULL reads as not holding.
        *msg: the message, in parts, any of them a term. Each part is
            ``str()``-ed and the parts are joined with nothing between them.
        exc_cls: the exception class, or a Nu yielding one.

    Notes:
        - A literal ``cond`` folds at compile: ``False`` leaves nothing,
          ``True`` leaves the ``Raise``.

    Example:
        >>> _ = nu.run(nu.Reject(False, "never"))
        >>> nu.run(nu.Reject(nu.Int(nu.Add(1, 1)) == 2, "two is ", 2, exc_cls=ValueError))
        Traceback (most recent call last):
            ...
        ValueError: two is 2
    """
    from nu.core.flows.control import IfDo

    return IfDo(cond, Raise(message(*msg), exc_cls=exc_cls))


def Ensure(cond: object, *msg: object, exc_cls: type[BaseException] | Nu = RuntimeError) -> Nu:  # noqa: N802
    """Raise ``exc_cls`` with ``msg`` unless ``cond`` holds, else nothing.

    The mirror of :func:`Reject`: name what must be. A flow; where a value
    goes, use :class:`~nu.core.errors.Require`.

    Args:
        cond: what must hold; NULL reads as not holding, so it raises.
        *msg: the message, in parts, as :func:`Reject` takes them.
        exc_cls: the exception class, or a Nu yielding one.

    Example:
        >>> _ = nu.run(nu.Ensure(nu.Int(nu.Add(1, 1)) == 2, "never"))
        >>> nu.run(nu.Ensure(nu.Str("a").isdigit(), "not a number: ", "a", exc_cls=ValueError))
        Traceback (most recent call last):
            ...
        ValueError: not a number: a
    """
    from nu.core.flows.control import IfDo
    from nu.core.logical import Not

    return IfDo(Not(cond), Raise(message(*msg), exc_cls=exc_cls))
