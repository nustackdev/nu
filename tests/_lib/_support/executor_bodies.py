"""Module-level bodies every executor can run, for the conformance suite.

Importable by reference, so they cross a ``spawn`` (mp) or a Ray actor
(cluster) as well as running in this process (tasks, threads). What a body
did is observed through a file it writes, which works the same in any
process.

- ``ok_body()``: a short sleep, ends ``ok``.
- ``fail_body()``: raises ``ZeroDivisionError``.
- ``cooperative()``: waits for its interrupt (``until_interrupted()``).
- ``polling()``: loops on ``interrupted()`` with a short sleep.
- ``stubborn()``: deaf to interrupts, loops forever with a short sleep
  (a cancel at an await ends it).
- ``Spin(seconds)``: a sync busy loop no cancel can reach (a kill can).
- ``AGuarded(path, seconds)``: an async sleep whose ``finally`` writes
  ``path`` (async only).
- ``Mark(path, value)``: writes ``str(value)`` to ``path``; both children.
- ``Marker``: a fabric for the caller-context check.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import nu
from _support.pool_workers import AGuarded, Marker, Spin
from nu.engine.structure import Declared
from nu.lang import ScalarAction
from nustd.executor import ops


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = [
    "AGuarded",
    "Mark",
    "Marker",
    "Spin",
    "cooperative",
    "fail_body",
    "ok_body",
    "polling",
    "stubborn",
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
