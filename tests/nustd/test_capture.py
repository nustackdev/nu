"""nustd.capture: a body's stdout and stderr, kept apart from other bodies' in the same process."""

from __future__ import annotations

import asyncio
import contextvars
import io
import sys
import threading
from contextlib import redirect_stdout

import pytest

import nu
from nu import Context
from nu.lang import ScalarAction
from nustd import capture
from nustd.capture.fabric import Output


OUT = capture.OutputRef()


class Got(nu.Shape):
    a = nu.mem.ListRef.slot(object)
    b = nu.mem.ListRef.slot(object)


def _ctx() -> tuple[dict, Context]:
    data: dict = {"a": [], "b": []}
    return data, Context().bind(dict, data, Got)


def _texts(entries: list) -> list[tuple[str, str]]:
    return [(stream, text) for _, stream, text in entries]


def _captured(body: nu.Nu, into: nu.Nu, **kw: object) -> nu.Nu:
    """``body`` captured, all it wrote put in ``into`` at the end."""
    return capture.capture(body=body >> into.extend(OUT.take(final=True)), **kw)


def _writes(fn: object) -> nu.Nu:
    """``fn``, a host function that prints, as an Action writing stdout, the honest shape for it."""
    atom = nu.host(lambda _stream: fn(), name="Writes", base=ScalarAction, mutates=frozenset({0}))
    return atom(nu.STDOUT)


def _say(*lines: str) -> nu.Nu:
    """A host function writing ``lines`` with Python's own print, as a library would."""

    def say() -> int:
        for line in lines:
            print(line, file=sys.stdout)
        return 0

    return _writes(say)


# --- what is caught -------------------------------------------------------


def test_a_nu_print_is_caught() -> None:
    data, ctx = _ctx()
    nu.run(_captured(nu.print("hi"), Got.a), ctx)
    assert _texts(data["a"]) == [("stdout", "hi")]


def test_plain_python_prints_are_caught() -> None:
    data, ctx = _ctx()
    nu.run(_captured(_say("one", "two") >> nu.print("three"), Got.a), ctx)
    assert _texts(data["a"]) == [("stdout", "one"), ("stdout", "two"), ("stdout", "three")]


def test_stdout_and_stderr_keep_their_order() -> None:
    data, ctx = _ctx()
    body = nu.print("out") >> nu.print("err", file=nu.STDERR) >> nu.print("out again")
    nu.run(_captured(body, Got.a), ctx)
    assert _texts(data["a"]) == [("stdout", "out"), ("stderr", "err"), ("stdout", "out again")]


def test_what_is_caught_does_not_reach_the_process_stream() -> None:
    _, ctx = _ctx()
    seen = io.StringIO()
    with redirect_stdout(seen):
        nu.run(_captured(nu.print("hidden"), Got.a), ctx)
        nu.run(nu.print("shown"))
    assert seen.getvalue() == "shown\n"


def test_an_unfinished_line_waits_for_a_final_take() -> None:
    out = Output()
    out.write("stdout", "par")
    assert not out.pending
    assert out.take() == []
    out.write("stdout", "tial")
    assert [e[2] for e in out.take(final=True)] == ["partial"]


def test_cap_drops_the_oldest_lines() -> None:
    data, ctx = _ctx()
    nu.run(_captured(nu.print("1") >> nu.print("2") >> nu.print("3"), Got.a, cap=2), ctx)
    assert [e[2] for e in data["a"]] == ["2", "3"]


# --- side by side ----------------------------------------------------------


async def test_concurrent_captures_keep_their_lines_apart() -> None:
    data, ctx = _ctx()

    def one(tag: str, into: nu.Nu, delay: float) -> nu.Nu:
        body = nu.print(tag, 1) >> nu.Delay(delay) >> _say(f"{tag} 2") >> nu.Delay(delay)
        return _captured(body >> nu.print(tag, 3), into)

    await nu.arun(nu.Parallel(one("a", Got.a, 0.02), one("b", Got.b, 0.01)), ctx)
    assert [e[2] for e in data["a"]] == ["a 1", "a 2", "a 3"]
    assert [e[2] for e in data["b"]] == ["b 1", "b 2", "b 3"]


async def test_a_thread_started_with_the_context_is_caught() -> None:
    data, ctx = _ctx()

    async def in_thread() -> int:
        await asyncio.to_thread(print, "from a thread")
        return 0

    await nu.arun(_captured(_writes(in_thread), Got.a), ctx)
    assert _texts(data["a"]) == [("stdout", "from a thread")]


def test_a_thread_started_without_the_context_is_not_caught() -> None:
    data, ctx = _ctx()
    seen = io.StringIO()

    def bare_thread() -> int:
        t = threading.Thread(target=print, args=("lost",))
        t.start()
        t.join()
        return 0

    with redirect_stdout(seen):
        nu.run(_captured(_writes(bare_thread), Got.a), ctx)
    assert data["a"] == []
    assert seen.getvalue() == "lost\n"


def test_a_nested_capture_keeps_its_own_lines() -> None:
    data, ctx = _ctx()
    inner = _captured(nu.print("inner"), Got.b)
    nu.run(_captured(nu.print("outer") >> inner, Got.a), ctx)
    assert [e[2] for e in data["a"]] == ["outer"]
    assert [e[2] for e in data["b"]] == ["inner"]


# --- draining while the body runs -----------------------------------------


async def test_a_take_inside_the_body_drains_what_came_so_far() -> None:
    data, ctx = _ctx()
    body = (
        nu.print("first")
        >> Got.a.extend(OUT.take())
        >> nu.IfDo(OUT.pending(), nu.print("never"))
        >> nu.print("second")
        >> Got.b.extend(OUT.take(final=True))
    )
    await nu.arun(capture.capture(body=body), ctx)
    assert [e[2] for e in data["a"]] == ["first"]
    assert [e[2] for e in data["b"]] == ["second"]


def test_take_outside_a_capture_raises() -> None:
    _, ctx = _ctx()
    with pytest.raises(RuntimeError, match="no capture open"):
        nu.run(Got.a.extend(OUT.take()), ctx)


def test_the_router_passes_writes_through_outside_a_capture() -> None:
    nu.run(capture.capture(body=nu.print("x") >> OUT.take()))
    seen = io.StringIO()
    with redirect_stdout(seen):
        capture.fabric.install()
        print("plain")
    assert seen.getvalue() == "plain\n"
    assert contextvars.copy_context().get(capture.fabric.current) is None
