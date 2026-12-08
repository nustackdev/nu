"""Capture: the bracket that catches what its body writes to stdout and stderr."""

from __future__ import annotations

import contextlib
from contextlib import contextmanager
from typing import TYPE_CHECKING, cast

from nu.lang import UNSET, Bracket, Unset

from .fabric import Output, current, install


if TYPE_CHECKING:
    from collections.abc import Iterator

    from nu.lang import IntArg, Nu
    from nu.lang.runtime import Context


__all__ = ["Capture", "capture"]


class Capture(Bracket):
    """Catch what the body writes to ``sys.stdout`` and ``sys.stderr``, apart from any other body's.

    Args:
        cap: the most lines held untaken, or a term yielding it; past it
            the oldest drop. Left out, or None, holds all.
        body: the tree that runs captured. Leave it out to use the bracket
            inside a ``With``.

    Notes:
        - Binds a fresh ``Output`` for the body, read through ``OutputRef``:
          ``take`` drains it, ``pending`` asks if there is anything. A term
          inside the body can drain it while the body still runs.
        - What is caught does not reach the process's own streams.
        - Caught: writes from the body's task and every task it starts, and
          from threads started with the context copied (``asyncio.to_thread``,
          nu's own pools). Not: threads started without it, C code or a
          subprocess writing to the file descriptor, or a handle to the
          stream taken before the first capture. See ``nustd.capture.fabric``.
        - A capture opened inside another catches its own body; the outer
          one sees none of it.
        - Unlike ``nustd.contextlib.redirect_stdout`` the swap is per body,
          so captures open side by side keep their lines apart.
    """

    def __init__(self, cap: IntArg | Unset = UNSET, *, body: Nu | Unset = UNSET) -> None:
        # Children: [body, cap]. Left out, cap is None: every line is held.
        super().__init__(body, None if cap is UNSET else cap)

    @contextmanager
    def _open(  # pyright: ignore[reportIncompatibleMethodOverride] - config named
        self, ctx: Context, cap: object
    ) -> Iterator[Context]:
        install()
        out = Output(None if cap is None else int(cast("int", cap)))
        token = current.set(out)
        try:
            yield ctx.bind(Output, out)
        finally:
            # A body that ended in another context leaves the reset to it.
            with contextlib.suppress(ValueError):
                current.reset(token)


def capture(cap: IntArg | Unset = UNSET, *, body: Nu | Unset = UNSET) -> Capture:
    """Catch what ``body`` writes to stdout and stderr; see :class:`Capture`."""
    return Capture(cap, body=body)
