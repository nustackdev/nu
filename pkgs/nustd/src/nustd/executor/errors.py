"""The errors every executor raises, named after the state they report.

- ``ExecutorError``: the base of the ones below.
- ``Unsupported(kind, verb)``: the executor has no such verb. Raised before
  anything happens: at build when the executor is known statically, at run
  in the thunk before any effect.
- ``UnknownHandle``: a handle of this kind this executor never issued, or
  whose record is long gone. A ``KeyError``.
- ``WorkerGone``: the worker a call targets is gone, or went while it
  waited. Always carries a ``cause``.
- ``ExecutorClosed``: a launch or dispatch on a closed or closing executor.
- ``Cancelled``: a ``Teleport`` whose remote body was ended by a ``Cancel``
  from someone else; the worker is still up.

There is no ``Interrupted`` error: an interrupt is a request, the body ends
however it likes, and the task's exit says ``interrupted``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from collections.abc import Mapping


__all__ = [
    "Cancelled",
    "ExecutorClosed",
    "ExecutorError",
    "UnknownHandle",
    "Unsupported",
    "WorkerGone",
]


class ExecutorError(RuntimeError):
    """The base of every executor error."""


class Unsupported(ExecutorError):  # noqa: N818 - a state, not an error kind
    """The executor has no such verb, or not for this shape of call.

    Args:
        kind: the executor kind (``"mp"``, ``"cluster"``, ``"tasks"``, ``"threads"``).
        verb: the verb or capability asked for.
        reason: why, when there is more to say than "it has none".
    """

    def __init__(self, kind: str, verb: str, reason: str | None = None) -> None:
        self.kind = kind
        self.verb = verb
        self.reason = reason
        msg = f"{kind} executor does not support {verb!r}"
        if reason:
            msg = f"{msg}: {reason}"
        super().__init__(msg)

    def __reduce__(self) -> tuple:
        return (type(self), (self.kind, self.verb, self.reason))


class UnknownHandle(KeyError):  # noqa: N818 - a state, not an error kind
    """A handle this executor never issued, or whose record is long gone."""


class WorkerGone(ExecutorError):  # noqa: N818 - a state, not an error kind
    """The worker a call targets is gone, or went while it waited.

    Args:
        message: what happened, for the traceback.
        handle: the worker's handle, when there is one.
        cause: why it ended (``stopped``, ``killed``, ``crashed``,
            ``init_failed``, ``parent_died``). An executor waits for the exit
            before raising, so this is set whenever the exit was seen.
        exitcode: its exit code, where the executor has one.
    """

    def __init__(
        self,
        message: str = "the worker is gone",
        *,
        handle: Mapping[str, object] | None = None,
        cause: str | None = None,
        exitcode: int | None = None,
    ) -> None:
        super().__init__(message)
        self.handle = dict(handle) if handle is not None else None
        self.cause = cause
        self.exitcode = exitcode

    @property
    def wid(self) -> object:
        """The worker's id within its pool, from the handle (compat with mp's ``wid``)."""
        return None if self.handle is None else self.handle.get("wid")

    def __reduce__(self) -> tuple:
        return (_rebuild, (type(self), self.args, self.__dict__))


class ExecutorClosed(WorkerGone):
    """A launch or dispatch on an executor that is closed or closing."""


class Cancelled(ExecutorError):  # noqa: N818 - a state, not an error kind
    """A ``Teleport`` whose remote body was ended by a ``Cancel``. The worker is still up.

    Args:
        message: what happened, for the traceback.
        handle: the worker's handle.
        job: the request's job id on that worker, where the executor has one.
    """

    def __init__(
        self,
        message: str = "cancelled",
        *,
        handle: Mapping[str, object] | None = None,
        job: object = None,
    ) -> None:
        super().__init__(message)
        self.handle = dict(handle) if handle is not None else None
        self.job = job

    @property
    def wid(self) -> object:
        """The worker's id within its pool, from the handle (compat with mp's ``wid``)."""
        return None if self.handle is None else self.handle.get("wid")

    def __reduce__(self) -> tuple:
        return (_rebuild, (type(self), self.args, self.__dict__))


def _rebuild(cls: type, args: tuple, state: dict) -> BaseException:
    """Unpickle a keyword-only error: positional args, then its attributes."""
    exc = cls.__new__(cls)
    BaseException.__init__(exc, *args)
    exc.__dict__.update(state)
    return exc
