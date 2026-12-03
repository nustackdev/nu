"""The errors every pool raises, named after the state they report.

- ``PoolError``: the base of the ones below.
- ``Unsupported(kind, verb)``: the pool has no such verb, or not for this
  shape of call. Raised before anything happens: at build when the pool is
  known statically, at run in the thunk before any effect.
- ``UnknownHandle``: a handle this pool never issued, or whose record is
  long gone. A ``KeyError``.
- ``CarrierGone``: the carrier a call targets is gone, or went while it
  waited. Always carries a ``cause``.
- ``PoolClosed``: a launch or dispatch on a closed or closing pool.
- ``Cancelled``: a ``Teleport`` whose run was ended by a ``Cancel`` from
  someone else; the carrier is still up.

There is no ``Interrupted`` error: an interrupt is a request, the body ends
however it likes, and the run's exit says ``interrupted``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from collections.abc import Mapping


__all__ = [
    "Cancelled",
    "CarrierGone",
    "PoolClosed",
    "PoolError",
    "UnknownHandle",
    "Unsupported",
]


class PoolError(RuntimeError):
    """The base of every pool error."""


class Unsupported(PoolError):  # noqa: N818 - a state, not an error kind
    """The pool has no such verb, or not for this shape of call.

    Args:
        kind: the pool kind, e.g. ``"mp"`` or ``"tasks"``.
        verb: the verb or capability asked for.
        reason: why, when there is more to say than "it has none".
    """

    def __init__(self, kind: str, verb: str, reason: str | None = None) -> None:
        self.kind = kind
        self.verb = verb
        self.reason = reason
        msg = f"{kind} pool does not support {verb!r}"
        if reason:
            msg = f"{msg}: {reason}"
        super().__init__(msg)

    def __reduce__(self) -> tuple:
        return (type(self), (self.kind, self.verb, self.reason))


class UnknownHandle(KeyError):  # noqa: N818 - a state, not an error kind
    """A handle this pool never issued, or whose record is long gone."""


class CarrierGone(PoolError):  # noqa: N818 - a state, not an error kind
    """The carrier a call targets is gone, or went while it waited.

    Args:
        message: what happened, for the traceback.
        handle: the carrier's handle, when there is one.
        cause: why it ended (``stopped``, ``killed``, ``crashed``,
            ``init_failed``, ``parent_died``). A pool waits for the end
            before raising, so this is set whenever the end was seen.
        exitcode: its exit code, where the carrier has one.
    """

    def __init__(
        self,
        message: str = "the carrier is gone",
        *,
        handle: Mapping[str, object] | None = None,
        cause: str | None = None,
        exitcode: int | None = None,
    ) -> None:
        super().__init__(message)
        self.handle = dict(handle) if handle is not None else None
        self.cause = cause
        self.exitcode = exitcode

    def __reduce__(self) -> tuple:
        return (_rebuild, (type(self), self.args, self.__dict__))


class PoolClosed(CarrierGone):
    """A launch or dispatch on a pool that is closed or closing."""


class Cancelled(PoolError):  # noqa: N818 - a state, not an error kind
    """A ``Teleport`` whose run was ended by a ``Cancel``. The carrier is still up.

    Args:
        message: what happened, for the traceback.
        handle: the carrier's handle.
        run: the run's id, where the pool has one.
    """

    def __init__(
        self,
        message: str = "cancelled",
        *,
        handle: Mapping[str, object] | None = None,
        run: object = None,
    ) -> None:
        super().__init__(message)
        self.handle = dict(handle) if handle is not None else None
        self.run = run

    def __reduce__(self) -> tuple:
        return (_rebuild, (type(self), self.args, self.__dict__))


def _rebuild(cls: type, args: tuple, state: dict) -> BaseException:
    """Unpickle a keyword-only error: positional args, then its attributes."""
    exc = cls.__new__(cls)
    BaseException.__init__(exc, *args)
    exc.__dict__.update(state)
    return exc
