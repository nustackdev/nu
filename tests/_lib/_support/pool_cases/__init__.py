"""The pools the shared conformance suite runs over, one ``case_<kind>.py`` module each.

**This is the registration slot, and the only place a pool touches the
suite.** A pool joins by owning one module here, ``case_<kind>.py``, that
exports ``CASE = PoolCase(...)``. ``tests/nustd/pool/test_conformance.py``
parametrizes over whatever ``cases()`` discovers and gates every test on
the pool's ``capabilities``: it asserts the behaviour, or that the verb
raises ``Unsupported``. Nothing is marked xfail: a test fails until its
pool does what the ontology says.

Who owns what (so four people can work at once without touching shared
files):

- each pool owns ``nustd/pool/pools/<kind>/``, ``tests/nustd/pool/pools/<kind>/``
  and ``tests/_lib/_support/pool_cases/case_<kind>.py``;
- shared, needing no edits per pool: ``nustd/pool/`` (the protocol),
  ``tests/nustd/pool/*.py`` (the protocol tests and this suite), this
  ``__init__``, ``_support/pool_bodies.py``, and ``CHANGELOG.md`` (one bullet
  per commit, at the top of ``## Unreleased``; keep every bullet on merge).

Extension points a case sets (``PoolCase``):

- ``provide(body, **knobs)``: the pool's preset around ``body``. The suite
  passes only the knobs a test needs: ``limit`` (max carriers) and ``ctx``
  (a bracket every carrier holds its own of). Fix the rest here (a short
  ``grace``, ``strict=True`` where the pool has it, a name).
- ``runners``: ``("async",)``, or ``("async", "sync")`` with cap ``sync``.
- ``async_bodies``: False for a pool that refuses async-only bodies (threads);
  the suite then asserts the refusal instead.
- ``nest``: the kind of pool the nesting test opens in a held carrier's
  ``ctx`` (``"tasks"``; a pool whose carriers run the sync runner names a
  sync pool, ``"threads"``).
- ``available`` / ``marks``: skip with a reason when the backend is missing
  (cluster without a reachable Ray), and marks for every test.

A case module whose pool cannot be imported here (its backend missing)
should still import cleanly and set ``available`` to a function returning
False and a reason, so its tests skip with that reason instead of erroring.
"""

from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass, field
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

    import nu


__all__ = ["PoolCase", "cases"]


def _always() -> tuple[bool, str]:
    return True, ""


@dataclass(frozen=True)
class PoolCase:
    """How the conformance suite stands one pool up.

    Attributes:
        kind: the pool kind (``"mp"``, ``"cluster"``, ``"threads"``, ``"tasks"``).
        module: the pool module (``nustd.pool.pools.<kind>``): its facade
            ``Pool``, its ops and its preset ``pool``.
        provide: ``(body, **knobs) -> term``, the pool's preset around
            ``body``, untagged. ``knobs`` are ``limit`` and ``ctx`` when a
            test passes them, nothing otherwise.
        runners: the runners the pool works under.
        async_bodies: whether it runs async-only bodies (a ``Race``, an
            async sleep).
        nest: the pool kind the nesting test opens in a carrier's ctx.
        available: ``() -> (ok, reason)``; False skips the case's tests.
        marks: pytest marks applied to every test of the case.
    """

    kind: str
    module: ModuleType
    provide: Callable[..., nu.Nu]
    runners: tuple[str, ...] = ("async",)
    async_bodies: bool = True
    nest: str = "tasks"
    available: Callable[[], tuple[bool, str]] = _always
    marks: tuple = field(default_factory=tuple)


def cases() -> list[PoolCase]:
    """Every ``CASE`` exported by a ``case_*.py`` module in this package, by kind."""
    found: list[PoolCase] = []
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("case_"):
            module = importlib.import_module(f"{__name__}.{info.name}")
            found.append(module.CASE)
    return sorted(found, key=lambda case: case.kind)
