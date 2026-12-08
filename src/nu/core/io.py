"""IO: Python's ``print`` and ``input`` as Nu atoms, over the process's standard streams.

- ``print`` -> ``Print`` (writes, yields nothing -> Command)
- ``input`` -> ``Input`` (consumes a line and yields it -> Action)

Each holds a stream Ref in slot 0, declared in ``mutates``: :data:`STDOUT`,
:data:`STDERR` or :data:`STDIN`. The Ref names the stream; it does not
redirect it. It is there so the effect analysis sees two prints as two writes
to one thing and keeps them in order, rather than reading them as pure and
free to reorder.

The atoms call Python's own ``print`` and ``input``, which write to and read
from whatever ``sys.stdout`` / ``sys.stderr`` / ``sys.stdin`` are when they
run. So anything that swaps those streams (``contextlib.redirect_stdout``,
``nustd.contextlib.redirect_stdout``, ``nustd.capture``, pytest's
``capsys``) catches a Nu print the same way it catches a plain one.

For logging use ``nustd.logging``: it wraps Python's ``logging`` 1-1.
"""

from __future__ import annotations

import builtins
import sys
from typing import TYPE_CHECKING, cast

from nu.engine.structure import Declared
from nu.lang import UNSET, BoolArg, Command, Ref, ScalarAction, StrArg, Unset


if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import IO

    from nu.forms.primitives import Str
    from nu.lang.runtime import Runtime


__all__ = [
    "STDERR",
    "STDIN",
    "STDOUT",
    "Input",
    "Print",
    "StdioRef",
    "input",
    "print",
]


# --- the stream Refs --------------------------------------------------------


class StdioRef(Ref):
    """A Ref naming one of the process's standard streams. Three exist: STDOUT, STDERR, STDIN.

    Args:
        name: the stream, ``"stdout"``, ``"stderr"`` or ``"stdin"``.

    Notes:
        - Nothing to bind: the process already has its streams. Reading the
          Ref yields the stream as ``sys`` holds it at that moment, so a
          redirect in force is what it yields.
        - One Ref class for all three, so the effect analysis sees console
          IO as one thing and keeps it serial.

    Yields:
        The stream object, ``sys.stdout`` / ``sys.stderr`` / ``sys.stdin``.
    """

    def __init__(self, name: str) -> None:
        super().__init__()
        self._stream: str = name
        """Which stream this ref names: ``stdin``, ``stdout`` or ``stderr``."""

    def stream(self) -> IO:
        """The stream as ``sys`` holds it now."""
        return cast("IO", getattr(sys, self._stream))

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> IO:
            return self.stream()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> IO:
            return self.stream()

        return athunk

    def _write(self, rt: Runtime, value: str, nid: int) -> None:
        """Write ``value`` to the stream as it is."""
        self.stream().write(value)

    async def _awrite(self, rt: Runtime, value: str, nid: int) -> None:
        """Async sibling of :meth:`_write` (the stream itself is sync)."""
        self.stream().write(value)


STDOUT = StdioRef("stdout")
STDERR = StdioRef("stderr")
STDIN = StdioRef("stdin")


# --- atoms ------------------------------------------------------------------


class Print(Command):
    r"""Python's ``print`` of the values in slots 1.., to the stream the Ref in slot 0 names.

    Args:
        ref: the stream Ref, :data:`STDOUT` or :data:`STDERR` (``file`` in
            Python's ``print``).
        *values: the values to print.
        sep: separator between values.
        end: text appended after the last value.
        flush: flush the stream after writing.

    Notes:
        - Calls ``builtins.print`` with ``file`` set to the stream as ``sys``
          holds it when the atom runs, so a redirect in force catches it.
        - A Command: writes the stream Ref (declared in ``mutates``) and
          yields nothing.
        - Children are ``[ref, *values, sep, end, flush]``: the three options
          are always the last three, so any of them can be computed.
        - A NULL value raises TypeError, as it has no string form.

    Yields:
        Nothing (VOID).

    Example:
        >>> nu.run(Print(STDOUT, "hi"))[0]
        hi
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(
        self,
        ref: StdioRef,
        *values: object,
        sep: StrArg = " ",
        end: StrArg = "\n",
        flush: BoolArg = False,
    ) -> None:
        super().__init__(ref, *values, sep, end, flush)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("StdioRef", self._children[0])
        value_thunks = children[1:-3]
        sep_t, end_t, flush_t = children[-3:]

        def thunk(rt: Runtime) -> None:
            values = [vt(rt) for vt in value_thunks]
            builtins.print(
                *values,
                sep=str(sep_t(rt)),
                end=str(end_t(rt)),
                file=ref.stream(),
                flush=bool(flush_t(rt)),
            )

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        ref = cast("StdioRef", self._children[0])
        value_thunks = children[1:-3]
        sep_t, end_t, flush_t = children[-3:]

        async def athunk(rt: Runtime) -> None:
            values = [await vt(rt) for vt in value_thunks]
            sep, end, flush = str(await sep_t(rt)), str(await end_t(rt)), bool(await flush_t(rt))
            builtins.print(*values, sep=sep, end=end, file=ref.stream(), flush=flush)

        return athunk


class Input(ScalarAction):
    r"""Python's ``input``: reads one line from stdin and yields it.

    Args:
        ref: the stream Ref, :data:`STDIN`.

    Notes:
        - Calls ``builtins.input``, so it reads ``sys.stdin`` as it is when
          the atom runs, strips the newline, and raises ``EOFError`` at the
          end of input.
        - No prompt argument: a prompt is a stdout write, which this atom
          does not declare.
        - A ScalarAction: consuming a line writes the stdin Ref (declared in
          ``mutates``) and yields it, so two reads yield two lines.
        - Under an async run the read blocks the loop, as ``input`` does.

    Yields:
        The line read, newline stripped.
    """

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> str:
            return builtins.input()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> str:
            return builtins.input()

        return athunk


# --- wrappers (the user-facing surface; the Ref stays hidden) ---------------


def print(  # shadowing the builtin is intended
    *values: object,
    sep: StrArg = " ",
    end: StrArg = "\n",
    file: StdioRef | Unset = UNSET,
    flush: BoolArg = False,
) -> Print:
    r"""Print ``values``. Mirrors ``builtins.print``.

    Args:
        *values: the values to print.
        sep: separator between values.
        end: text appended after the last value.
        file: the stream, :data:`STDOUT` (default) or :data:`STDERR`. A Ref,
            not a term: it names what the atom writes, read at build.
        flush: flush the stream after writing.

    Notes:
        - Same signature as Python's ``print``, except ``file`` is a stream
          Ref rather than a Python IO object. To print elsewhere, redirect
          the stream around it (``nustd.contextlib.redirect_stdout``).

    Yields:
        The ``Print`` atom itself, not a Form: a Command yields nothing, so
        there is nothing to wrap. Drive it with ``run`` / ``arun`` or
        compose it in a Flow.

    Example:
        >>> nu.run(nu.print("hi"))[0]
        hi
    """
    return Print(STDOUT if file is UNSET else file, *values, sep=sep, end=end, flush=flush)


def input() -> Str:  # shadowing the builtin is intended
    r"""Read one line from stdin (newline stripped) and yield it as a ``Str``. Mirrors ``builtins.input``.

    Notes:
        - No prompt argument yet.
        - Raises ``EOFError`` at the end of input, as Python's does.

    Yields:
        A Nu ``Str`` wrapping the line read.
    """
    from nu.forms.primitives import Str

    return Str(Input(STDIN))
