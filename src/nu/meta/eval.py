"""``MEval``: drive a Nu term or a compiled program produced at runtime.

MEval is the escape hatch from the static compile-then-drive model, and the
last verb of the meta level. Its first child (the *carrier*) is a
scalar-yielding Nu subtree that, when evaluated, returns either a Nu term or
a compiled :class:`~nu.engine.Program`. A term is compiled against the same
schema as the outer program; a program is taken as it is, never recompiled,
and refused if it was compiled against another schema. Either way the inner
program passes the core ``LAWS`` (what Python ``nu.run`` validates with)
unless its second child, ``validate``, yields false; is checked against an
optional *promise*; and is driven inside the current Runtime. By default
``MEval`` is the in-tree mirror of ``nu.run`` (compile, validate, eval); with
``validate=False`` over a compiled program it is the mirror of ``nu.eval``.

Layered contract:

- Static composition matrix treats MEval as a *universal child* -- it
  slot-fits every parent row. The composition law cannot know what the
  carrier will produce, so we accept the placement statically and defer the
  discipline to:
- The core ``LAWS``, run over the inner program on every drive, unless the
  MEval's ``validate`` yields false (``MProgram.eval()``, or
  ``nu.mrun(..., skip_validation=True)``).
- A promise on the MEval term, pinning any subset of ``{sort, cardinality,
  has_async_only_atom, has_sync_only_atom}``. Runtime dispatch validates the
  inner tree's actual attributes against each pinned field and raises with a
  targeted message on mismatch (see :mod:`nu.meta.eval_promise`). Every field
  but ``sort`` is also the MEval's own value in the outer tree's folds.
- ``eval_carrier_is_scalar``: the one static law MEval adds. The carrier must
  itself yield a scalar (checked through Span transparency via
  ``CHILD_CARDINALITY``) so the runtime always gets exactly one term or
  program per evaluation.

Gotchas:

- MEval is opaque to the static effect walk (``COMPOSITION_EFFECTS``).
  Consumers that need to gate on possible dynamic effects read
  ``HAS_DYNAMIC`` and handle the subtree conservatively (see ``is_pure``,
  ``program_mutates``, ``atomic_steps``).
- Sync entry (``run``, ``eval``) driving an MEval whose inner tree turns out
  to hold an async-only atom raises deep in dispatch. Pin
  ``has_async_only_atom=True`` on the promise to be refused up front.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nu.engine.compilation import Program
from nu.engine.structure import Declared
from nu.lang.attributes import Attr, Cardinality, Sort
from nu.lang.attributes.execution import async_only_atoms
from nu.lang.kinds import Interaction
from nu.lang.nu import Nu
from nu.lang.sentinels import UNSET, Unset

from .eval_promise import PROMISE_FIELDS, EvalPromiseError, check_promise


if TYPE_CHECKING:
    from collections.abc import Callable

    from nu.lang.args import BoolArg
    from nu.lang.runtime import Runtime


__all__ = ["MEval"]


class MEval(Interaction):
    """Runs a Nu term or a compiled program the carrier produced at runtime.

    The carrier is evaluated like any other child and its value must be a Nu
    term or a compiled ``Program``. A term is compiled against the same
    schema as the outer program; a program is driven as it is. Either way it
    is validated against the core ``LAWS`` and driven in a nested Runtime
    that shares the outer ctx and budget, so the inner tree sees the same
    fabrics, the same bound resources and the same budget as the tree it was
    spliced into.

    This is the one place a Nu tree grows after compile time, so everything
    the static passes would have settled about the inner tree is deferred:
    to the laws and the promise, which are checked once the program is in
    hand, and to dispatch, which refuses an async-only atom in a sync drive.

    Args:
        carrier: a Nu subtree that yields a Nu term, or a compiled
            ``Program`` (what :class:`~nu.meta.compile.MCompile` yields),
            when evaluated.
        promise: expectations pinned on the inner tree, any subset of
            ``{"sort", "cardinality", "has_async_only_atom",
            "has_sync_only_atom"}``. An unknown key is a ``ValueError`` at
            construction.
        validate: run the core ``LAWS`` over the inner program before
            driving it: a bool, or a Nu yielding one, read on every drive.
            ``False`` drives it unjudged, the way ``nu.eval`` does; the
            promise, the schema check and the sync refusal still run,
            since they guard dispatch rather than judge the program.

    Notes:
        - The composition matrix treats an MEval as a universal child: it
          slot-fits every parent row, because no static pass can know what
          the carrier will produce.
        - ``eval_carrier_is_scalar`` is the one static law it adds. The
          carrier must resolve, through Span transparency, to a scalar
          yielder, so dispatch always gets exactly one term or program per
          evaluation.
        - The core ``LAWS`` run over the inner program on every drive, the
          same set ``nu.run`` validates with, so a dynamic program is held to
          what a static one is. A violation raises ``ValidationError``.
          ``validate=False`` skips them, for a program already judged (an
          ``MValidate`` upstream) or one the caller vouches for.
        - A term carrier is compiled on every evaluation. Nothing is cached,
          so an MEval over a term inside a loop recompiles once per
          iteration. Compile once with ``MCompile`` (``.compile()`` on the
          surface) and the carrier yields the same program every time,
          driven with no recompile.
        - A program compiled against a schema other than the running one is
          refused with ``EvalPromiseError``: its attributes were computed
          under different rules, so nothing settled about it holds here.
        - A ``cardinality`` field on the promise is also what the parent
          slot-fits against: without one the MEval presents as SCALAR, so an
          MEval whose inner tree is a stream has to pin it to be placed
          where a stream is wanted.
        - A ``sort`` promise matches on subsort, not identity, so pinning an
          interior sort accepts any descendant of it.
        - Opaque to the static effect walk. Consumers that need to gate on
          possible dynamic effects read ``Attr.HAS_DYNAMIC`` and treat the
          subtree conservatively (``is_pure``, ``program_mutates``,
          ``atomic_steps``).
        - A carrier that yields anything other than a Nu term or a Program
          raises ``EvalPromiseError``, the same error a contradicted promise
          does.
        - With ``has_async_only_atom`` and ``has_sync_only_atom`` promised,
          the MEval is planned like any other node: placement, the refusal
          of a sync ``run`` and the laws of ``ParallelThreaded`` and
          ``ParallelAsync`` follow from the promise. The smart ``Parallel``
          refuses an MEval, promised or not.
        - Unpromised, the inner tree runs where the MEval stands. A sync
          drive, a worker thread included, refuses an async-only atom with
          ``RuntimeError``. An async drive takes any atom; a sync-only one
          may block the loop.
        - Either way the inner tree is planned from its own root: portable
          arms of a ``Parallel`` in it take worker threads, if there are
          any, also where the MEval is on the loop.
        - Nothing the inner tree raises while running is caught here. Wrap
          the MEval in a ``TryCatch`` to keep a dynamic program's failure
          local to the subtree that ran it.

    Yields:
        Whatever the inner tree yields, unchanged. MEval adds no NULL rule of
        its own, so NULL from the inner tree passes straight out.

    Raises:
        ValidationError: the inner program breaks a core law (only when
            ``validate`` yields true).
        EvalPromiseError: the carrier yielded neither a term nor a program,
            the program was compiled against another schema, or the inner
            tree contradicts the promise.
        RuntimeError: the inner tree holds an async-only atom and the drive
            is sync.

    Example:
        >>> src = '''
        ... import nu
        ... def out():
        ...     return nu.Int(6) * nu.Int(7)
        ... '''
        >>> nu.run(nu.MEval(nu.MConstruct(src)))[0]
        42

        >>> nu.run(nu.MEval(nu.Literal(nu.Int(1) + nu.Int(2))))[0]
        3
    """

    _sort = Declared(value=Sort.DYNAMIC, name="sort")
    _cardinality = Declared(value=Cardinality.SCALAR, name="cardinality")

    def __init__(
        self,
        carrier: Nu,
        *,
        promise: dict[str, Any] | Unset = UNSET,
        validate: BoolArg = True,
    ) -> None:
        super().__init__(carrier, validate)
        self.dyn_promise: dict[str, Any] | None = None
        """What the carried tree is promised to be; None when nothing is promised."""
        if promise is not UNSET:
            unknown = set(promise) - PROMISE_FIELDS
            if unknown:
                msg = (
                    f"MEval promise has unknown field(s) {sorted(unknown)!r}; "
                    f"allowed: {sorted(PROMISE_FIELDS)!r}"
                )
                raise ValueError(msg)
            self.dyn_promise = dict(promise)

    def _promise(self) -> dict[str, Any]:
        return self.dyn_promise or {}

    @staticmethod
    def _resolve_inner(
        rt: Runtime, inner: object, promise: dict[str, Any], *, validate: object
    ) -> Program:
        """The program to drive: ``inner`` compiled or taken as is, validated, promise-checked.

        Validation is the law check and is skipped when ``validate`` is falsy.
        The schema check and the promise are dispatch safety and always run.
        """
        schema = rt.program._schema
        if isinstance(inner, Program):
            if inner._schema is not schema:
                msg = (
                    "MEval carrier produced a Program compiled against another schema; "
                    "compile the term against the running program's schema "
                    "(MCompile does) or hand MEval the term instead"
                )
                raise EvalPromiseError(msg)
            inner_program = inner
        elif isinstance(inner, Nu):
            from nu.engine.compilation import compile as _compile

            inner_program = _compile(inner, schema)
        else:
            msg = (
                f"MEval carrier produced {type(inner).__name__}; "
                "expected a Nu term or a compiled Program"
            )
            raise EvalPromiseError(msg)
        if validate:
            from nu.engine import validate as _validate
            from nu.lang.laws import LAWS

            _validate(inner_program, *LAWS)
        check_promise(inner_program, promise)
        return inner_program

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        promise = self._promise()
        carrier, validate = children

        def thunk(rt: Runtime) -> object:
            inner = carrier(rt)
            inner_program = MEval._resolve_inner(rt, inner, promise, validate=validate(rt))
            if inner_program.attrs[Attr.HAS_ASYNC_ONLY_ATOM][0]:
                named = ", ".join(async_only_atoms(inner_program))
                msg = (
                    f"MEval: the program built at run time is async-only ({named}) and this is "
                    "a sync run, or a worker thread; drive it with arun, on the event loop."
                )
                raise RuntimeError(msg)
            from nu.lang.runtime import Runtime as _Rt

            inner_rt = _Rt(inner_program, rt.ctx, budget=rt.budget)
            return inner_rt.eval()

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        promise = self._promise()
        carrier, validate = children

        async def athunk(rt: Runtime) -> object:
            inner = await carrier(rt)
            inner_program = MEval._resolve_inner(rt, inner, promise, validate=await validate(rt))
            from nu.lang.runtime import Runtime as _Rt

            inner_rt = _Rt(inner_program, rt.ctx, budget=rt.budget)
            return await inner_rt.aeval()

        return athunk
