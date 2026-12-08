"""``MConstruct``: read python source, yield the Nu term it constructs.

The first verb of the meta level, the tree side of
:meth:`PyBrace.construct <nu.meta.brace.PyBrace.construct>`. ``MConstruct``
takes source text and gives back a Nu term; ``MEval`` drives a term produced
at runtime. Put together, ``MEval(MConstruct(source))`` is the whole "load a
stored program and run it" move, and the two halves stay separable: a tool
that only wants to type-check or inspect a stored program constructs it
without evaluating it. The surface spelling of the pair is
``nu.mrun(MSource(source).construct())``.

Where the source comes from is the tree's business. A literal is the demo
case, but the slot takes any ``Nu[str]``, so the real one - reading the
source out of kv at an address the program computed - is the same node with
a different child.

Where the term *lands* is not this atom's business. Re-rooting a snippet's
bare ref chains under the block that owns them is a transform, applied to the
constructed term by :class:`~nu.meta.transform.MTransform`
(``.construct().transform(rerooter(...))``).

Where it is *built* is ctx's business. ``MConstruct`` resolves a
:class:`~nu.meta.brace.PyBrace` off ``rt.ctx``; with none bound it falls
back to an in-process brace, so a bare ``MConstruct`` in a plain tree works
with no ceremony. Binding one is how a subtree opts into a different
interpreter, and ``brace=`` picks among several bound braces by tag, the same
single hashable tag ``Teleport`` takes.

Children and fields
-------------------

``[source, entry, filename, scope, brace]``, and no fields. Nothing here is
read before the program runs, so everything is a child, and a source
address, an entry point name, a scope and a brace tag are all things a
program can compute (a section path read from kv is the motivating case).
``scope`` is one child yielding the whole mapping: a plain mapping becomes a
``DictOf`` of its values, so each value can be a term, and a term yielding a
dict can stand in for the lot.

Failures
--------

A :class:`~nu.meta.diagnostics.Diagnostic` becomes a raised
:class:`~nu.meta.diagnostics.ConstructionError`. ``MConstruct`` yields a Nu
term or raises; it never yields a Diagnostic, because a downstream ``MEval``
would have to re-check for one on every value that passes through it. The
record itself stays reachable on ``.diagnostic``, which is what a feedback
loop handing the failure back to its author reads.

Async classification: portable. The construction is blocking (a venv brace
sits on a pipe read for its whole duration), so ``_acompile`` runs it
off-thread rather than declaring the atom async-only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from nu.lang import ScalarQuery
from nu.lang.sentinels import UNSET, Unset

from .brace import PyBrace
from .diagnostics import ConstructionError, Diagnostic
from .source import DEFAULT_ENTRY, DEFAULT_FILENAME


if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from nu.lang import StrArg
    from nu.lang.args import DictArg
    from nu.lang.nu import Nu
    from nu.lang.runtime import Runtime


__all__ = ["MConstruct"]


# The brace an MConstruct uses when nothing is bound. Stateless and reusable: an
# in-process brace holds no child and no cross-call state, so one shared
# instance is the same thing as one per node.
_FALLBACK = PyBrace()


class MConstruct(ScalarQuery):
    """Constructs a Nu term from python source, in the brace bound on ctx.

    The source is a whole module, not an expression, and the term comes from
    calling its entry point. The entry point's own signature is the scope
    contract: it declares by name what it needs, ``scope`` offers values by
    name, and only the intersection is passed. So a snippet says what it
    depends on rather than trusting an out-of-band convention about what
    happens to be in scope.

    Constructing is not running. ``MConstruct`` gives back the term and
    stops there, which is what a tool that wants to inspect or type-check a
    stored program needs; ``MEval(MConstruct(source))`` is the pair that
    also drives it.

    Args:
        source: python source for a whole module. Any ``Nu[str]``; a bare
            string auto-wraps into a Literal.
        entry: name of the entry point in that module: a term, or a function
            returning one.
        scope: plain-data values offered to the entry point, bound by
            parameter name: a mapping whose values may be computed terms, or
            one Nu yielding the whole dict. They must end up picklable for a
            venv brace.
        filename: name frames and diagnostics attribute the source to.
        brace: tag identifying the :class:`~nu.meta.brace.PyBrace` on ctx,
            or any Nu yielding one. Omit for the untagged singleton, or for
            no brace at all.

    Notes:
        - Every argument is a child, evaluated on each run, so all of them
          are computable: reading the source out of kv at an address the
          program itself worked out is the same node with a different
          child.
        - The brace is resolved off ``rt.ctx`` at evaluation, by
          ``PyBrace`` plus the ``brace`` tag. With nothing bound it falls
          back to a shared in-process brace, so a bare ``MConstruct`` in a
          plain tree needs no bracket.
        - Only plain data crosses into a brace. A venv brace pickles the
          scope to another interpreter, where a live object from this one
          does not exist, so the snippet imports what it needs and takes
          values.
        - Scope keys the entry point does not declare are dropped rather
          than passed. A declared parameter with no offer and no default is
          a construction failure, not a ``TypeError``.
        - Every way the snippet can fail is one failure: the source does not
          parse, module-level code raises, the entry point is missing or is
          neither a term nor callable, it raises, or it returns something
          that is not a Nu.
          All five come back as a ``Diagnostic`` and are raised as one
          ``ConstructionError``.
        - It never yields a Diagnostic, only raises. A downstream ``MEval``
          would otherwise have to re-check every value passing through it
          for one.
        - The traceback in a diagnostic renders the snippet's actual source
          lines, because the source is seeded into ``linecache`` under
          ``filename`` before it is compiled.
        - Portable across sync and async. Construction is blocking (a venv
          brace sits on a pipe read for its whole duration), so the async
          path runs it off-thread rather than making the atom async-only.
        - Where the term lands is a separate step: transform the result with
          :class:`~nu.meta.transform.MTransform` (``.transform()`` on the
          surface) to re-root it under its block.

    Yields:
        The Nu term the entry point returned, unevaluated.

    Raises:
        ConstructionError: the source did not construct. The record is on
            ``.diagnostic``.

    Example:
        >>> src = '''
        ... import nu
        ... def out(n):
        ...     return nu.Int(n) * nu.Int(10)
        ... '''
        >>> nu.run(nu.MConstruct(src, scope={"n": 4}))[0]
        Int(Mul(Int(4), Int(10)))

        >>> try:
        ...     nu.run(nu.MConstruct("def out( "))
        ... except nu.meta.ConstructionError as err:
        ...     print(err.diagnostic)
        source does not parse: '(' was never closed (line 1)
    """

    def __init__(
        self,
        source: StrArg,
        *,
        entry: StrArg = DEFAULT_ENTRY,
        scope: Mapping[str, object] | DictArg[str, object] | Unset = UNSET,
        filename: StrArg = DEFAULT_FILENAME,
        brace: object = UNSET,
    ) -> None:
        super().__init__(source, entry, filename, _scope_child(scope), brace)

    @staticmethod
    def _brace_of(rt: Runtime, raw: object) -> PyBrace:
        """The brace bound under ``raw`` (UNSET for untagged), or the shared in-process one."""
        tag: tuple[object, ...] = () if raw is UNSET else (raw,)
        if rt.ctx.has(PyBrace, *tag):
            return rt.ctx.get(PyBrace, *tag)
        return _FALLBACK

    @staticmethod
    def _term(result: object) -> Nu:
        """Unwrap a construct result, turning a Diagnostic into a raise."""
        if isinstance(result, Diagnostic):
            raise ConstructionError(result)
        return cast("Nu", result)

    def _compile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        source, entry, filename, scope_t, brace_t = children

        def thunk(rt: Runtime) -> object:
            text, point, where = source(rt), entry(rt), filename(rt)
            scope = dict(scope_t(rt))
            built = MConstruct._brace_of(rt, brace_t(rt)).construct(
                text, entry=point, scope=scope, filename=where
            )
            return MConstruct._term(built)

        return thunk

    def _acompile(self, nid: int, children: tuple[Callable, ...]) -> Callable:
        source, entry, filename, scope_t, brace_t = children

        async def athunk(rt: Runtime) -> object:
            text, point, where = await source(rt), await entry(rt), await filename(rt)
            scope = dict(await scope_t(rt))
            built = await MConstruct._brace_of(rt, await brace_t(rt)).aconstruct(
                text, entry=point, scope=scope, filename=where
            )
            return MConstruct._term(built)

        return athunk


def _scope_child(scope: Mapping[str, object] | DictArg[str, object] | Unset) -> Nu:
    """The scope as its child: a term as given, a mapping as a ``DictOf`` of its values.

    UNSET is the empty mapping.
    """
    from nu.forms.collections_interactions import DictOf
    from nu.lang.nu import Nu

    if isinstance(scope, Nu):
        return scope
    return cast("Callable[..., Nu]", DictOf)(**({} if scope is UNSET else scope))
