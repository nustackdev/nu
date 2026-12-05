"""The capture terms: ``Take``, which drains what was caught, and ``Pending``, which asks if there is any."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.engine.structure import Declared
from nu.lang import Nu, ScalarAction, ScalarQuery
from nu.lang.null import is_null

from .fabric import Output


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["Pending", "Take", "output_of"]


def output_of(value: object) -> Output:
    """The ``Output`` behind the ref's value; NULL means no capture is open."""
    if is_null(value) or value is None:
        raise RuntimeError("no capture open; wrap with nustd.capture.capture(body=...)")
    if not isinstance(value, Output):
        raise TypeError(f"the capture slot yielded {type(value).__name__}, not an Output")
    return value


class Take(ScalarAction):
    """The lines caught and not taken yet, oldest first; taking them empties the buffer.

    Args:
        ref: the capture, an ``OutputRef``.
        final: take an unfinished last line too, as when the body is done.

    Notes:
        - An Action: it yields the lines and forgets them in one step, so
          two takes never yield the same line.

    Yields:
        A list of ``[ts, stream, text]`` entries.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, ref: Nu, final: object = False) -> None:
        super().__init__(ref, final)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref, final = children

        def thunk(rt: Runtime) -> list:
            return output_of(ref(rt)).take(final=bool(final(rt)))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref, final = children

        async def athunk(rt: Runtime) -> list:
            return output_of(await ref(rt)).take(final=bool(await final(rt)))

        return athunk


class Pending(ScalarQuery):
    """Whether a whole line was caught since the last take.

    Args:
        ref: the capture, an ``OutputRef``.

    Yields:
        A ``bool``.
    """

    def __init__(self, ref: Nu) -> None:
        super().__init__(ref)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        (ref,) = children

        def thunk(rt: Runtime) -> bool:
            return output_of(ref(rt)).pending

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        (ref,) = children

        async def athunk(rt: Runtime) -> bool:
            return output_of(await ref(rt)).pending

        return athunk
