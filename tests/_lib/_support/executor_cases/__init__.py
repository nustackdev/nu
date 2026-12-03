"""The executors the shared conformance suite runs over, one ``case_<kind>.py`` module each.

**This is the registration slot.** An executor joins the suite by adding one
module here, ``case_<kind>.py``, that exports ``CASE = ExecutorCase(...)``.
Nothing else changes: ``tests/nustd/executor/test_conformance.py``
parametrizes over whatever ``cases()`` discovers, and gates every test on
``CASE.facade.capabilities``, asserting the behaviour or that the verb
raises ``Unsupported``. Each wave 1 branch owns exactly its own case file.

A case module whose executor cannot be imported here (its backend missing)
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

    import nu
    from nustd.executor import Facade


__all__ = ["ExecutorCase", "cases"]


def _always() -> tuple[bool, str]:
    return True, ""


@dataclass(frozen=True)
class ExecutorCase:
    """How the conformance suite stands one executor up.

    Attributes:
        kind: the executor kind (``"mp"``, ``"cluster"``, ``"tasks"``, ``"threads"``).
        provide: ``body -> term`` that provides the executor (its preset,
            untagged) around ``body``. Use a short ``grace`` (about 2 s) so
            the close tests stay quick, and ``strict=True`` where the
            executor has it.
        facade: the module's ``Executor`` class; its ``capabilities`` gate
            every test.
        runners: the runners the executor works under: ``("async",)``, or
            ``("async", "sync")`` with cap ``sync``.
        pending: ``(facade, body) -> term`` yielding the handle of a task
            that is dispatched and still pending (eg behind a ``limit=1``
            blocker it dispatches first), for the revoke tests; None when
            the executor never has a pending state a caller can see (mp,
            cluster).
        available: ``() -> (ok, reason)``; False skips the case's tests
            with that reason (cluster without a reachable Ray).
        marks: pytest marks applied to every test of the case (cluster:
            ``(pytest.mark.ray,)``).
        async_bodies: whether it runs async-only bodies (a ``Race``, an
            async sleep). False for threads, which refuse them at dispatch;
            the suite then asserts the refusal instead.
    """

    kind: str
    provide: Callable[[nu.Nu], nu.Nu]
    facade: type[Facade]
    runners: tuple[str, ...] = ("async",)
    pending: Callable[[Facade, nu.Nu], nu.Nu] | None = None
    available: Callable[[], tuple[bool, str]] = _always
    marks: tuple = field(default_factory=tuple)
    async_bodies: bool = True


def cases() -> list[ExecutorCase]:
    """Every ``CASE`` exported by a ``case_*.py`` module in this package, by kind."""
    found: list[ExecutorCase] = []
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("case_"):
            module = importlib.import_module(f"{__name__}.{info.name}")
            found.append(module.CASE)
    return sorted(found, key=lambda case: case.kind)
