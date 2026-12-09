"""Module-level bodies every pool can run, for the conformance suite.

Importable by reference, so they cross a ``spawn`` (mp) or a Ray actor
(cluster) as well as running in this process (threads, tasks). What a body
did is observed through a file it writes, which works the same in any
process. Every body here compiles for both runners unless it says so.

- ``ok_body()``: a short sleep, ends ``ok``.
- ``fail_body()``: raises ``ZeroDivisionError``.
- ``cooperative()``: waits for its interrupt (``until_interrupted()``).
- ``polling()``: loops on ``interrupted()`` with a short sleep.
- ``stubborn()``: deaf to interrupts, loops forever with a short sleep
  (a cancel at an await ends it).
- ``Spin(seconds)``: a sync busy loop no cancel can reach (a kill can).
- ``OwnCancel()`` / ``Interrupts()``: raise ``CancelledError`` /
  ``KeyboardInterrupt`` with no verb asked (a cancel nobody asked for).
- ``AGuarded(path, seconds)``: an async sleep whose ``finally`` writes
  ``path`` (async only).
- ``Mark(path, value)``: writes ``str(value)`` to ``path``; both children.
- ``Marker``: a fabric for the caller-context check.
- ``Token`` / ``token(label, path)`` / ``TokenOf()``: a carrier ctx probe.
  ``token(...)`` is a bracket (a ``Provide`` with no body) for a pool's or a
  carrier's ``ctx``; each ``Token`` instance draws a fresh value
  ``"<label>:<hex>"`` when it comes up and, given a ``path``, appends
  ``up <value>`` there, and ``down <value>`` when it is torn down.
  ``TokenOf()`` yields the nearest ``Token``'s value, so two runs on one
  carrier read the same value and runs on two carriers read two.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import TYPE_CHECKING

import nu
from _support.pool_carriers import AGuarded, Interrupts, Marker, OwnCancel, Spin
from nu.engine.structure import Declared
from nu.lang import ScalarAction, ScalarQuery
from nustd.pool import ops


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = [
    "AGuarded",
    "Interrupts",
    "Mark",
    "Marker",
    "OwnCancel",
    "Spin",
    "Token",
    "TokenOf",
    "cooperative",
    "fail_body",
    "ok_body",
    "polling",
    "stubborn",
    "token",
]


def ok_body() -> nu.Nu:
    """A short sleep: ends ``ok``."""
    return nu.Delay(0.05)


def fail_body() -> nu.Nu:
    """Raises ``ZeroDivisionError``: ends ``failed``."""
    return nu.Div(1, 0)


def cooperative() -> nu.Nu:
    """Waits until interrupted, then ends."""
    return ops.until_interrupted()


def polling() -> nu.Nu:
    """Polls ``interrupted()`` every 10 ms until it is set."""
    return nu.WhileDo(nu.Not(ops.interrupted()), nu.Delay(0.01))


def stubborn() -> nu.Nu:
    """Deaf to interrupts: loops forever on a short sleep. A cancel at the sleep ends it."""
    return nu.ForeverDo(nu.Delay(0.01))


class Mark(ScalarAction):
    """Writes ``str(value)`` to ``path``: how a body reports from wherever it ran."""

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, path: object, value: object) -> None:
        super().__init__(path, value)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            Path(children[0](rt)).write_text(str(children[1](rt)))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            Path(await children[0](rt)).write_text(str(await children[1](rt)))

        return athunk


def _append(path: str | None, line: str) -> None:
    if path:
        with Path(path).open("a") as f:
            f.write(line + "\n")


class Token(nu.Fabric):
    """A fabric that draws a fresh value when it comes up: one per carrier ctx.

    Args:
        label: the value's prefix.
        path: a file to append ``up <value>`` / ``down <value>`` to, or None.
    """

    def __init__(self, label: str = "ctx", path: str | None = None) -> None:
        self.label = label
        self.path = path
        self.value: str | None = None

    def setup(self, ctx: object) -> None:
        self.value = f"{self.label}:{secrets.token_hex(6)}"
        _append(self.path, f"up {self.value}")

    def cleanup(self) -> None:
        _append(self.path, f"down {self.value}")


def token(label: str = "ctx", path: object = None) -> nu.Provide:
    """A ``Token`` bracket for a ``ctx``: no body, the pool or carrier opens it."""
    return nu.Provide(Token, kwargs={"label": label, "path": None if path is None else str(path)})


class TokenOf(ScalarQuery):
    """The value of the nearest ``Token`` bound on the Context."""

    def __init__(self) -> None:
        super().__init__()

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return rt.ctx.get(Token).value

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return rt.ctx.get(Token).value

        return athunk
