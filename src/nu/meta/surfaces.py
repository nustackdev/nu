"""The methods of the meta level's three values: source, term, program.

Each family carries one kind of value through the tree, named after the
Python class it carries (form bare, surface and ref suffixed)::

    MSourceSurface   source text that constructs a term   MSource, MSourceRef
    MNuSurface       a Nu term, code held as data          MNu
    MProgramSurface  a compiled engine Program             MProgram

The verbs are plain methods that return composed Nu, one atom each, so the
pipeline reads left to right and every step stays a node in the tree::

    MSource --.construct()--> MNu --.transform()--> MNu --.compile()--> MProgram
        --.validate()--> MProgram --.eval()--> value

They mirror ``nu.lang`` one to one: ``.compile()`` is ``nu.compile``,
``.validate()`` is ``nu.validate``, ``.eval()`` is ``nu.eval``, and
:func:`~nu.meta.run.mrun` is ``nu.run`` (compile, validate, eval in one
step). No value has a ``.run()``.

The verbs are not overridable per substrate. Where a value comes from is the
child's business, and the child is what differs between a literal and a
stored ref.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nu.lang import Surface
from nu.lang.sentinels import UNSET, Unset

from .source import DEFAULT_ENTRY, DEFAULT_FILENAME


if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from typing import Any

    from nu.engine import Law
    from nu.lang import Nu, StrArg, Transform
    from nu.lang.args import BoolArg, DictArg, ListArg

    from .forms import MNu, MProgram


__all__ = ["MNuSurface", "MProgramSurface", "MSourceSurface"]


def _running(
    carrier: Nu,
    promise: dict[str, Any] | Unset,
    on_error: object,
    *,
    validate: BoolArg = True,
) -> Nu:
    """``MEval(carrier)``, in a ``TryCatch`` for construction and validation when ``on_error``."""
    from nu.core.errors import TryCatch
    from nu.engine.validation import ValidationError

    from .diagnostics import ConstructionError
    from .eval import MEval

    running = MEval(carrier, promise=promise, validate=validate)
    if on_error is UNSET:
        return running
    return TryCatch(running, catch=on_error, errors=(ConstructionError, ValidationError))


def _packed(items: tuple[object, ...], what: str) -> object:
    """Verb arguments as one child: a lone Nu as given, plain values as a tuple."""
    from nu.lang.nu import Nu

    if any(isinstance(item, Nu) for item in items):
        if len(items) != 1:
            msg = f"pass {what} as plain values, or as one Nu yielding a list of them, not both"
            raise TypeError(msg)
        return items[0]
    return items


class MSourceSurface(Surface):
    """The methods of ``MSource``, shared by the ``MSource`` form and every ref that holds one."""

    def construct(
        self,
        *,
        entry: StrArg = DEFAULT_ENTRY,
        scope: Mapping[str, object] | DictArg[str, object] | Unset = UNSET,
        filename: StrArg = DEFAULT_FILENAME,
        brace: object = UNSET,
    ) -> MNu:
        """The term this source constructs, without running it.

        Args:
            entry: name of the entry point in the source module: a term, or a
                function returning one.
            scope: plain-data values offered to the entry point, bound by
                parameter name: a mapping whose values may be computed terms,
                or one Nu yielding the whole dict.
            filename: name frames and diagnostics attribute the source to.
            brace: tag identifying the :class:`~nu.meta.brace.PyBrace` on
                ctx. Omit for the untagged singleton, or for no brace.

        Notes:
            - Constructing runs the module body and calls the entry point,
              so a snippet with import-time side effects has them here even
              though nothing evaluates the term afterwards.
            - The construct step is always written out: nothing runs a
              source directly. Running is ``nu.mrun(src.construct())``.

        Yields:
            The constructed term, as an ``MNu``.

        Raises:
            ConstructionError: at runtime, when the source did not
                construct. The record is on ``.diagnostic``.

        Example:
            >>> src = '''
            ... import nu
            ... def out(n):
            ...     return nu.Int(n) * 10
            ... '''
            >>> nu.run(nu.mrun(nu.MSource(src).construct(scope={"n": 4})))[0]
            40
        """
        from .construct import MConstruct
        from .forms import MNu

        return MNu(MConstruct(self, entry=entry, scope=scope, filename=filename, brace=brace))


class MNuSurface(Surface):
    """The methods of ``MNu``: a Nu term as a value, ready to rewrite or compile."""

    def transform(self, *transforms: Transform | ListArg[Transform]) -> MNu:
        """This term after each transform, applied left to right.

        Args:
            *transforms: ``Nu -> Nu`` callables, or one Nu yielding a list of
                them (a transform chosen at run time).

        Notes:
            - ``.transform(f, g)`` is the same as ``.transform(f).transform(g)``.
            - Only a term has this verb: rewriting happens before compiling,
              never after.
            - The transforms are applied in the tree, wherever it runs, so a
              body shipped to a pool is transformed on the other side.

        Yields:
            The transformed term, as an ``MNu``.

        Raises:
            TypeError: at build time, when a Nu is mixed with plain
                transforms; at runtime, when a transform returns a non-Nu.

        Example:
            >>> def doubled(term):
            ...     return term * 2
            >>> nu.run(nu.mrun(nu.MNu.of(nu.Int(21)).transform(doubled)))[0]
            42
        """
        from .forms import MNu
        from .transform import MTransform

        return MNu(MTransform(self, _packed(transforms, "transforms")))  # type: ignore[arg-type]

    def compile(self) -> MProgram:
        """This term compiled against the running program's schema.

        Notes:
            - Chained verbs read the one yield, so a
              ``.compile().validate(...).eval()`` compiles exactly once.
            - No laws run here, as ``nu.compile`` runs none.

        Yields:
            The compiled program, as an ``MProgram``.

        Example:
            >>> nu.run(nu.MNu.of(nu.Int(6) * 7).compile().validate().eval())[0]
            42
        """
        from .compile import MCompile
        from .forms import MProgram

        return MProgram(MCompile(self))


class MProgramSurface(Surface):
    """The methods of ``MProgram``: a compiled program as a value, to judge or drive."""

    def validate(self, *laws: Law | ListArg[Law]) -> MProgram:
        """This program, once every law holds on it.

        Args:
            *laws: ``Law`` objects, or one Nu yielding a list of them. None
                given is the core ``LAWS``, what ``nu.validate`` checks.

        Notes:
            - Yields the same program, so an ``.eval()`` after it drives what
              was judged, with no recompile.
            - Laws given replace the core ones, as ``nu.engine.validate``
              takes exactly what it is handed. Chain two to hold a program
              to both: ``.validate().validate(law)``.

        Yields:
            The same program, as an ``MProgram``.

        Raises:
            ValidationError: at runtime, on an error-level violation.

        Example:
            >>> nu.run(nu.MNu.of(nu.Int(6) * 7).compile().validate().eval())[0]
            42
        """
        from .forms import MProgram
        from .validate import MValidate

        packed = _packed(laws, "laws") if laws else UNSET
        return MProgram(MValidate(self, packed))  # type: ignore[arg-type]

    def eval(
        self,
        *,
        promise: dict[str, Any] | Unset = UNSET,
        on_error: Nu | Callable[..., Nu] | Unset = UNSET,
    ) -> Nu:
        """Drive this program as it is, with no law check.

        Args:
            promise: expectations pinned on the inner tree, as
                :class:`~nu.meta.eval.MEval` takes them.
            on_error: branch to run when construction or validation fails
                upstream in the chain: a lambda over the caught error, or a
                tree that reads none. Given one, the whole thing is wrapped
                in a ``TryCatch`` filtered to ``ConstructionError`` and
                ``ValidationError``, and a lambda gets the caught error as
                its parameter (``err.exception`` is the live exception).

        Notes:
            - The mirror of ``nu.eval``: no laws run here. Judge the program
              first with ``.validate()``, or use ``nu.mrun`` for compile,
              validate and drive in one step.
            - What still runs is dispatch safety: the schema check, the
              promise, and the sync refusal of async-only atoms.
            - Unpromised, the program runs where this stands, as
              :class:`~nu.meta.eval.MEval` says.
            - No recompile: ``MEval`` drives the program the chain compiled.
            - The result is one ``MEval``, so the program runs exactly once
              however many places read the yield.
            - ``on_error`` catches construction and validation only. What the
              program raises while running propagates.

        Yields:
            What the program yields when driven.

        Example:
            >>> nu.run(nu.MNu.of(nu.Int(6) * 7).compile().validate().eval())[0]
            42
        """
        return _running(self, promise, on_error, validate=False)
