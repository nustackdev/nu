"""Tests for the IO core atoms (nu.core.io): Python's print and input over the std streams.

``Print`` and ``Input`` call Python's own ``print`` / ``input``, so the tests
redirect ``sys.stdout`` / ``sys.stderr`` and patch ``sys.stdin`` the way any
Python code would. We check both the structure the language assigns (sort,
cardinality, the slot-0 stream WRITE) and real execution, sync and async.

Logging lives at ``nustd.logging`` -- see ``tests/nustd/test_logging.py``.
"""

from __future__ import annotations

import asyncio
import io as _io
from contextlib import redirect_stderr, redirect_stdout

import pytest

from nu import arun, run
from nu.core.io import (
    STDERR,
    STDIN,
    STDOUT,
    Input,
    Print,
    StdioRef,
)
from nu.core.io import input as nu_input
from nu.core.io import print as nu_print
from nu.lang import Cardinality, Sort
from nu.lang.attributes import Attr, Effect
from nu.lang.helpers import compile


# --- sorts ---------------------------------------------------------------


def test_print_is_a_command() -> None:
    assert Print._sort.value is Sort.SCALAR_COMMAND


def test_input_is_a_scalar_action() -> None:
    assert Input._sort.value is Sort.SCALAR_ACTION


# --- cardinality ---------------------------------------------------------


def test_print_yields_nothing() -> None:
    assert Print._cardinality.value is Cardinality.VOID


def test_input_yields_a_scalar() -> None:
    assert Input._cardinality.value is Cardinality.SCALAR


# --- effect attribution (the slot-0 fabric write) ------------------------


def test_print_declares_a_write_through_its_fabric_ref() -> None:
    program = compile(nu_print("x"))
    effects = program.attr((), Attr.COMPOSITION_EFFECTS)
    # The fabric is identified by the concrete Ref class; print writes to it.
    assert (StdioRef, Effect.WRITE) in effects


def test_input_declares_a_write_through_its_fabric_ref() -> None:
    # Wrapped in a Str; the WRITE propagates up the subtree.
    program = compile(nu_input())
    effects = program.attr((), Attr.COMPOSITION_EFFECTS)
    assert (StdioRef, Effect.WRITE) in effects


# --- functional: execution over redirected streams -----------------------


def test_print_writes_to_stdout() -> None:
    buf = _io.StringIO()
    with redirect_stdout(buf):
        value, _ = run(nu_print("hello", 42))
    assert value is None  # a Command yields nothing
    assert buf.getvalue() == "hello 42\n"


def test_print_no_args_is_a_blank_line() -> None:
    buf = _io.StringIO()
    with redirect_stdout(buf):
        run(nu_print())
    assert buf.getvalue() == "\n"


def test_input_reads_a_line(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", _io.StringIO("first line\nsecond line\n"))
    line, _ = run(nu_input())
    assert line == "first line"  # newline stripped


def test_print_runs_on_async_path() -> None:
    buf = _io.StringIO()
    with redirect_stdout(buf):
        asyncio.run(arun(nu_print("async", "world")))
    assert buf.getvalue() == "async world\n"


def test_input_runs_on_async_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", _io.StringIO("typed\n"))
    line, _ = asyncio.run(arun(nu_input()))
    assert line == "typed"


def test_input_raises_eof_at_the_end_of_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", _io.StringIO(""))
    with pytest.raises(EOFError):
        run(nu_input())


def test_print_follows_a_redirect_made_after_the_tree_was_built() -> None:
    # The Ref names the stream; the stream is looked up when the atom runs.
    program = nu_print("late")
    buf = _io.StringIO()
    with redirect_stdout(buf):
        run(program)
    assert buf.getvalue() == "late\n"


# --- Python-identical print kwargs (sep, end, file, flush) ---------------


def test_print_honors_sep_kwarg() -> None:
    buf = _io.StringIO()
    with redirect_stdout(buf):
        run(nu_print("a", "b", "c", sep=", "))
    assert buf.getvalue() == "a, b, c\n"


def test_print_honors_end_kwarg() -> None:
    buf = _io.StringIO()
    with redirect_stdout(buf):
        run(nu_print("no newline", end=""))
    assert buf.getvalue() == "no newline"


def test_print_empty_sep_and_end() -> None:
    buf = _io.StringIO()
    with redirect_stdout(buf):
        run(nu_print("a", "b", "c", sep="", end=""))
    assert buf.getvalue() == "abc"


def test_print_to_stderr_via_file_kwarg() -> None:
    err = _io.StringIO()
    with redirect_stderr(err):
        run(nu_print("to stderr", file=STDERR))
    assert err.getvalue() == "to stderr\n"


def test_print_flush_calls_stream_flush() -> None:
    class _Recording(_io.StringIO):
        def __init__(self) -> None:
            super().__init__()
            self.flushed = 0

        def flush(self) -> None:  # type: ignore[override]
            self.flushed += 1

    buf = _Recording()
    with redirect_stdout(buf):
        run(nu_print("x", flush=True))
    assert buf.flushed == 1


def test_print_no_flush_by_default() -> None:
    class _Recording(_io.StringIO):
        def __init__(self) -> None:
            super().__init__()
            self.flushed = 0

        def flush(self) -> None:  # type: ignore[override]
            self.flushed += 1

    buf = _Recording()
    with redirect_stdout(buf):
        run(nu_print("x"))
    assert buf.flushed == 0


# --- the singletons ------------------------------------------------------


def test_stdout_and_stdin_are_distinct_singletons() -> None:
    assert STDOUT is not STDIN
    assert isinstance(STDOUT, StdioRef)
    # repr comes from nu.lang.render, off the payload - no per-class __repr__.
    assert repr(STDOUT) == "StdioRef(stream='stdout')"
