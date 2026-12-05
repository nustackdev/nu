"""``MCompile``: compile a term into a program inside a running program.

The tree side of :func:`nu.compile`. The carrier yields a Nu term; ``MCompile``
compiles it against the running program's schema and yields the compiled
:class:`~nu.engine.Program`: indexed, attributed, its thunks emitted. Nothing
is validated and nothing runs.

A program is a runtime value from here on. :class:`~nu.meta.validate.MValidate`
judges it, :class:`~nu.meta.eval.MEval` drives it with no recompile, and
because ``MEval`` refuses a program built under another schema, compiling
against the running one is what makes the two meet.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import ScalarQuery
from nu.lang.nu import Nu


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.engine import Program
    from nu.lang.runtime import Runtime


__all__ = ["MCompile"]


class MCompile(ScalarQuery):
    """Compiles the term its child yields against the running program's schema.

    Args:
        term: a Nu yielding the term to compile (an ``MConstruct``, an
            ``MTransform``, a ``Literal`` holding a tree).

    Notes:
        - Compiled against ``rt.program``'s schema, the same one ``MEval``
          compiles a term against, so a program from here is one ``MEval``
          accepts.
        - Compiling is not validating. The core laws run when ``MEval``
          drives the program; ``MValidate`` runs any others before that.
        - A program holds per-node closures, so it lives in one process and
          refuses to pickle. Ship the term and compile it where it runs.
        - Compiles on every evaluation. Read the yield once and pass it on
          (``.compile()`` then chained verbs do) to compile exactly once.

    Yields:
        The compiled ``Program``.

    Raises:
        TypeError: the child did not yield a Nu term.

    Example:
        >>> program, _ = nu.run(nu.MCompile(nu.Literal(nu.Int(6) * 7)))
        >>> type(program).__name__
        'Program'
        >>> nu.run(nu.MEval(nu.Literal(program)))[0]
        42
    """

    @staticmethod
    def _program(rt: Runtime, term: object) -> Program:
        """``term`` compiled against ``rt``'s schema."""
        from nu.engine.compilation import compile as _compile

        if not isinstance(term, Nu):
            msg = f"MCompile: the term child yielded {type(term).__name__}, not a Nu term"
            raise TypeError(msg)
        return _compile(term, rt.program._schema)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        (term,) = children

        def thunk(rt: Runtime) -> object:
            return MCompile._program(rt, term(rt))

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        (term,) = children

        async def athunk(rt: Runtime) -> object:
            return MCompile._program(rt, await term(rt))

        return athunk
