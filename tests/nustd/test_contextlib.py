"""nustd.contextlib: redirect_stdout and redirect_stderr, Python's process wide swaps as brackets."""

from __future__ import annotations

import asyncio
import io
import sys

import nu
import nustd.contextlib as contextlib


def test_redirect_stdout_catches_a_nu_print() -> None:
    buf = io.StringIO()
    nu.run(contextlib.redirect_stdout(buf, body=nu.print("hi")))
    assert buf.getvalue() == "hi\n"


def test_redirect_stdout_catches_plain_python_writes() -> None:
    def chatty() -> int:
        print("from python")
        return 1

    buf = io.StringIO()
    value, _ = nu.run(contextlib.redirect_stdout(buf, body=nu.host(chatty)()))
    assert value == 1
    assert buf.getvalue() == "from python\n"


def test_redirect_stderr_catches_prints_to_stderr() -> None:
    buf = io.StringIO()
    nu.run(contextlib.redirect_stderr(buf, body=nu.print("oops", file=nu.STDERR)))
    assert buf.getvalue() == "oops\n"


def test_the_old_stream_is_back_after_the_body() -> None:
    before = sys.stdout
    nu.run(contextlib.redirect_stdout(io.StringIO(), body=nu.print("x")))
    assert sys.stdout is before


def test_the_old_stream_is_back_when_the_body_raises() -> None:
    before = sys.stdout
    boom = nu.host(lambda: 1 / 0)()
    try:
        nu.run(contextlib.redirect_stdout(io.StringIO(), body=boom))
    except ZeroDivisionError:
        pass
    assert sys.stdout is before


def test_redirects_nest() -> None:
    outer, inner = io.StringIO(), io.StringIO()
    body = nu.print("a") >> contextlib.redirect_stdout(inner, body=nu.print("b")) >> nu.print("c")
    nu.run(contextlib.redirect_stdout(outer, body=body))
    assert outer.getvalue() == "a\nc\n"
    assert inner.getvalue() == "b\n"


def test_redirect_runs_on_the_async_path() -> None:
    buf = io.StringIO()
    asyncio.run(nu.arun(contextlib.redirect_stdout(buf, body=nu.print("async"))))
    assert buf.getvalue() == "async\n"


def test_redirect_works_inside_a_with() -> None:
    buf = io.StringIO()
    nu.run(nu.With(contextlib.redirect_stdout(buf), body=nu.print("w")))
    assert buf.getvalue() == "w\n"
