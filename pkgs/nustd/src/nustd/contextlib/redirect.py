"""The redirect brackets: ``RedirectStdout`` and ``RedirectStderr``, Python's process wide stream swaps."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING, ClassVar

from nu.lang import UNSET, Bracket, Unset


if TYPE_CHECKING:
    from collections.abc import Iterator

    from nu.lang import Nu
    from nu.lang.runtime import Context


__all__ = ["RedirectStderr", "RedirectStdout", "redirect_stderr", "redirect_stdout"]


class _Redirect(Bracket):
    """Point one ``sys`` stream at a target for the body's span."""

    _stream: ClassVar[str]

    def __init__(self, target: object, *, body: Nu | Unset = UNSET) -> None:
        # Children: [body, target].
        super().__init__(body, target)

    @contextmanager
    def _open(  # pyright: ignore[reportIncompatibleMethodOverride] - config named
        self, ctx: Context, target: object
    ) -> Iterator[Context]:
        old = getattr(sys, self._stream)
        setattr(sys, self._stream, target)
        try:
            yield ctx
        finally:
            setattr(sys, self._stream, old)


class RedirectStdout(_Redirect):
    """Python's ``contextlib.redirect_stdout``: ``sys.stdout`` is ``target`` for the body's span.

    Args:
        target: what to write to instead, any object with ``write``, such
            as an ``io.StringIO`` or an open file, or a term yielding one.
        body: the tree that runs redirected. Leave it out to use the
            bracket inside a ``With``.

    Notes:
        - Process wide, as Python's is. See ``nustd.capture`` for output
          told apart per body.
        - Catches what goes through ``sys.stdout``: ``nu.print``, Python's
          ``print``, any library writing there. Not C code or a subprocess
          writing to file descriptor 1 directly.
    """

    _stream = "stdout"


class RedirectStderr(_Redirect):
    """Python's ``contextlib.redirect_stderr``: ``sys.stderr`` is ``target`` for the body's span.

    Args:
        target: what to write to instead, or a term yielding it.
        body: the tree that runs redirected.

    Notes:
        - Same rules as :class:`RedirectStdout`, for ``sys.stderr``.
    """

    _stream = "stderr"


def redirect_stdout(target: object, *, body: Nu | Unset = UNSET) -> RedirectStdout:
    """``sys.stdout`` pointed at ``target`` for the body's span; see :class:`RedirectStdout`."""
    return RedirectStdout(target, body=body)


def redirect_stderr(target: object, *, body: Nu | Unset = UNSET) -> RedirectStderr:
    """``sys.stderr`` pointed at ``target`` for the body's span; see :class:`RedirectStderr`."""
    return RedirectStderr(target, body=body)
