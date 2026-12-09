"""Bodies and a ctx probe for the cluster pool fuzzer (``fuzz_cluster.py``).

Importable by reference, so they cross into a Ray actor. Each tells what it
did by appending a line to a file named by its tag in the round's directory
(``<event> <pid> <wall time>``), which works the same from any process on
the machine.

- ``Ev(path, event)``: appends ``event`` (``enter``, ``leave``, ``raise``).
- ``Ret(path, value)``: appends ``enter`` and ``leave`` and yields ``value``:
  a whole instant body.
- ``Boom(path)``: appends ``raise`` and raises ``FuzzBoom``.
- ``Exit(path)``: appends ``raise`` and calls ``sys.exit(3)`` on the actor.
- ``Unpicklable(path)``: appends ``leave`` and yields a value no pickle
  takes (a lock).
- ``Probe``: a ctx fabric that appends ``up`` / ``down`` with its pid, slow
  or failing on demand.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

import nu
from nu.engine.structure import Declared
from nu.lang import ScalarAction, ScalarQuery


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.runtime import Runtime


__all__ = ["Boom", "CtxBoom", "Ev", "Exit", "FuzzBoom", "Probe", "Ret", "Unpicklable", "note"]


class FuzzBoom(Exception):  # noqa: N818
    """What a raising body raises."""


class CtxBoom(Exception):  # noqa: N818
    """What a failing ctx raises."""


def note(path: str, event: str) -> None:
    with Path(path).open("a") as f:
        f.write(f"{event} {os.getpid()} {time.time():.6f}\n")


class _Leaf(ScalarQuery):
    """A leaf body step: ``_do(path)`` runs in both runners."""

    def __init__(self, path: str) -> None:
        super().__init__()
        self._path = path

    def _do(self) -> object:
        raise NotImplementedError

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            return self._do()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            return self._do()

        return athunk


class Ev(ScalarAction):
    """Appends ``event`` to ``path``."""

    _mutates = Declared(value=frozenset({0}), name="mutates")

    def __init__(self, path: str, event: str) -> None:
        super().__init__(path, event)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        def thunk(rt: Runtime) -> object:
            note(children[0](rt), children[1](rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        async def athunk(rt: Runtime) -> object:
            note(await children[0](rt), await children[1](rt))

        return athunk


class Ret(_Leaf):
    """A whole instant body: ``enter``, ``leave``, then its tag as the value."""

    def _do(self) -> object:
        note(self._path, "enter")
        note(self._path, "leave")
        return Path(self._path).name


class Boom(_Leaf):
    def _do(self) -> object:
        note(self._path, "raise")
        raise FuzzBoom(Path(self._path).name)


class Exit(_Leaf):
    def _do(self) -> object:
        note(self._path, "raise")
        sys.exit(3)


class Unpicklable(_Leaf):
    def _do(self) -> object:
        note(self._path, "leave")
        return threading.Lock()


class Probe(nu.Fabric):
    """A ctx that notes its setups and teardowns (with its pid), slow or failing on demand."""

    def __init__(
        self, path: str = "", up_delay: float = 0.0, up_fail: bool = False, down_delay: float = 0.0
    ) -> None:
        self.path = path
        self.up_delay = up_delay
        self.up_fail = up_fail
        self.down_delay = down_delay

    def setup(self, ctx: object) -> None:
        note(self.path, "try")
        if self.up_delay:
            time.sleep(self.up_delay)
        if self.up_fail:
            raise CtxBoom(self.path)
        note(self.path, "up")

    def cleanup(self) -> None:
        if self.down_delay:
            time.sleep(self.down_delay)
        note(self.path, "down")
