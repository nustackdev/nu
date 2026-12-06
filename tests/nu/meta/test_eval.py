"""MEval: dynamic evaluation of Nu terms and compiled programs produced at runtime.

Covers the compile-side surface (HAS_DYNAMIC fold, composition matrix,
eval_carrier_is_scalar law, observability + is_pure gates) and the
runtime dispatch (happy path, a compiled program carrier with no recompile,
another schema refused, the core laws enforced, promise mismatches,
sync-entry-with-async-only-inner, forced-mode Parallel + MEval).
"""

from __future__ import annotations

import pytest
from _support.dyn_carriers import ConstCarrier
from _support.law_terms import Brk, Cmd, FlowS, Q, R, Stream
from _support.laws import assert_fails, assert_passes, violations

from nu.core.flows import Parallel, ParallelAsync, ParallelThreaded
from nu.core.flows.parallel import AnyN, Race
from nu.engine.structure import Declared
from nu.engine.validation import ValidationError
from nu.lang import (
    Attr,
    Cardinality,
    ScalarQuery,
    Sort,
)
from nu.lang.helpers import arun, run
from nu.lang.helpers import compile as nu_compile
from nu.meta import EvalPromiseError, MEval


# --- HAS_DYNAMIC fold ---------------------------------------------------


def _attr(term, attr, path=()):
    program = nu_compile(term)
    nid = program.id_of[path]
    return program.attrs[attr][nid]


def test_has_dynamic_false_on_bare_query() -> None:
    assert _attr(Q(), Attr.HAS_DYNAMIC) is False


def test_has_dynamic_true_at_dyn_root() -> None:
    assert _attr(MEval(ConstCarrier(Q())), Attr.HAS_DYNAMIC) is True


def test_has_dynamic_folds_up_through_flow() -> None:
    tree = FlowS(Cmd(R()), MEval(ConstCarrier(Q())))
    assert _attr(tree, Attr.HAS_DYNAMIC) is True


def test_has_dynamic_folds_through_span() -> None:
    tree = Brk(MEval(ConstCarrier(Q())))
    assert _attr(tree, Attr.HAS_DYNAMIC) is True


def test_has_dynamic_true_at_nested_dyn() -> None:
    inner = MEval(ConstCarrier(Q()))
    tree = MEval(ConstCarrier(inner))
    assert _attr(tree, Attr.HAS_DYNAMIC) is True


# --- Composition matrix: MEval is universal ------------------------------


def test_dyn_slot_fits_as_value_child() -> None:
    # Q's row accepts an MEval (universal child).
    assert_passes(Q(MEval(ConstCarrier(Q()))))


def test_dyn_slot_fits_as_work_child_under_strategy() -> None:
    # Strategy's row is _WORK only; MEval joins via _UNIVERSAL.
    assert_passes(FlowS(Cmd(R()), MEval(ConstCarrier(Q()))))


def test_dyn_slot_fits_under_bracket() -> None:
    assert_passes(Brk(MEval(ConstCarrier(Q()))))


# --- MEval as parent: carrier must be scalar (through Span) --------------


def test_dyn_scalar_carrier_passes() -> None:
    assert_passes(MEval(Q()))


def test_dyn_scalar_carrier_through_bracket_passes() -> None:
    assert_passes(MEval(Brk(Q())))


def test_dyn_stream_carrier_fails() -> None:
    assert_fails(MEval(Stream()), "eval_carrier_is_scalar")


def test_dyn_command_carrier_fails_composition() -> None:
    # Cmd is not value-yielding; the matrix rejects it before the carrier law.
    fired = [v.law for v in violations(MEval(Cmd(R())))]
    assert "composition" in fired


# --- is_pure gate ------------------------------------------------------


def test_is_pure_returns_false_under_dyn() -> None:
    from nu.tree.effects import is_pure

    assert is_pure(MEval(ConstCarrier(Q()))) is False


def test_is_pure_returns_false_when_dyn_nested_inside_span() -> None:
    from nu.tree.effects import is_pure

    assert is_pure(Brk(MEval(ConstCarrier(Q())))) is False


# --- program_mutates warning silenced under MEval ------------------------


def test_program_mutates_silent_under_dyn() -> None:
    fired = [v for v in violations(MEval(ConstCarrier(Q()))) if v.law == "program_mutates"]
    assert not fired


def test_program_mutates_silent_when_dyn_is_a_flow_child() -> None:
    fired = [v for v in violations(FlowS(MEval(ConstCarrier(Q())))) if v.law == "program_mutates"]
    assert not fired


# --- Parallel-family placement laws over MEval ---------------------------


def test_smart_parallel_rejects_dyn_child() -> None:
    with pytest.raises(ValidationError) as exc:
        from nu.lang.helpers import validate

        validate(nu_compile(Parallel(MEval(ConstCarrier(Q())), Cmd(R()))))
    assert "no_dynamic_under_smart_parallel" in str(exc.value) or "smart Parallel" in str(exc.value)


def test_parallel_threaded_accepts_dyn_at_compile() -> None:
    from nu.lang.helpers import validate

    validate(nu_compile(ParallelThreaded(MEval(ConstCarrier(Q())))))


def test_parallel_async_accepts_dyn_at_compile() -> None:
    from nu.lang.helpers import validate

    validate(nu_compile(ParallelAsync(MEval(ConstCarrier(Q())))))


# --- Runtime dispatch: happy path ---------------------------------------


class _One(ScalarQuery):
    """A trivial ScalarQuery that yields the int 1 (for inner-MEval results)."""

    def _compile(self, nid, children):
        def thunk(rt):
            return 1

        return thunk

    def _acompile(self, nid, children):
        async def athunk(rt):
            return 1

        return athunk


def test_dyn_happy_path_sync() -> None:
    value, _ = run(MEval(ConstCarrier(_One())))
    assert value == 1


async def test_dyn_happy_path_async() -> None:
    value, _ = await arun(MEval(ConstCarrier(_One())))
    assert value == 1


# --- Runtime dispatch: carrier must produce a Nu term ------------------


class _NonNuCarrier(ScalarQuery):
    """A carrier that returns a plain int - not a Nu term."""

    def _compile(self, nid, children):
        def thunk(rt):
            return 42

        return thunk

    def _acompile(self, nid, children):
        async def athunk(rt):
            return 42

        return athunk


def test_dyn_carrier_producing_non_nu_raises() -> None:
    with pytest.raises(EvalPromiseError, match="expected a Nu term"):
        run(MEval(_NonNuCarrier()))


# --- Runtime dispatch: promise mismatch, per axis ----------------------


def test_eval_promise_sort_mismatch_raises() -> None:
    # Inner is a ScalarQuery; pin promise sort=SCALAR_ACTION -> mismatch.
    with pytest.raises(EvalPromiseError, match="promise mismatch on sort"):
        run(MEval(ConstCarrier(_One()), promise={"sort": Sort.SCALAR_ACTION}))


def test_eval_promise_cardinality_mismatch_raises() -> None:
    # Inner is a ScalarQuery (SCALAR); pin cardinality=STREAM -> mismatch.
    with pytest.raises(EvalPromiseError, match="promise mismatch on cardinality"):
        run(MEval(ConstCarrier(_One()), promise={"cardinality": Cardinality.STREAM}))


def test_eval_promise_has_async_only_atom_mismatch_raises() -> None:
    with pytest.raises(EvalPromiseError, match="promise mismatch on has_async_only_atom"):
        run(MEval(ConstCarrier(_One()), promise={"has_async_only_atom": True}))


def test_eval_promise_has_sync_only_atom_mismatch_raises() -> None:
    with pytest.raises(EvalPromiseError, match="promise mismatch on has_sync_only_atom"):
        run(MEval(ConstCarrier(_One()), promise={"has_sync_only_atom": True}))


def test_eval_promise_all_axes_pass_when_matched() -> None:
    value, _ = run(
        MEval(
            ConstCarrier(_One()),
            promise={
                "sort": Sort.SCALAR_QUERY,
                "cardinality": Cardinality.SCALAR,
                "has_async_only_atom": False,
                "has_sync_only_atom": False,
            },
        ),
    )
    assert value == 1


# --- Runtime dispatch: sync entry with async-only inner ----------------


class _AsyncOnlyLeaf(ScalarQuery):
    """A ScalarQuery declared async-only; folds into HAS_ASYNC_ONLY_ATOM."""

    _requires_async = Declared(value=True, name="requires_async")

    def _compile(self, nid, children):
        def thunk(rt):
            return 2

        return thunk

    def _acompile(self, nid, children):
        async def athunk(rt):
            return 2

        return athunk


def test_dyn_sync_entry_with_async_only_inner_raises() -> None:
    with pytest.raises(RuntimeError, match="async-only atom under sync"):
        run(MEval(ConstCarrier(_AsyncOnlyLeaf())))


# --- Runtime dispatch: forced-mode Parallel + MEval mismatches ----------


async def test_parallel_threaded_over_dyn_with_async_only_inner_raises() -> None:
    tree = ParallelThreaded(MEval(ConstCarrier(_AsyncOnlyLeaf())))
    with pytest.raises(RuntimeError, match=r"async-only atom under sync"):
        await arun(tree, max_parallel=2)


class _SyncOnlyLeaf(ScalarQuery):
    """A ScalarQuery declared sync-only; folds into HAS_SYNC_ONLY_ATOM."""

    async_affinity = Declared(value=False)

    def _compile(self, nid, children):
        def thunk(rt):
            return 3

        return thunk

    def _acompile(self, nid, children):
        async def athunk(rt):
            return 3

        return athunk


async def test_parallel_async_over_dyn_with_sync_only_inner_raises() -> None:
    # ParallelAsync forces the loop; the inner tree is sync-only. The forced
    # loop-mode + sync_atom_on_loop check surfaces this as an error/warning
    # during dispatch of the inner program. Confirm the invocation blows up.
    tree = ParallelAsync(MEval(ConstCarrier(_SyncOnlyLeaf())))
    with pytest.raises(RuntimeError, match=r"sync-only atom.*on the event loop"):
        await arun(tree, max_parallel=2)


async def test_race_over_dyn_with_sync_only_inner_raises() -> None:
    tree = Race(MEval(ConstCarrier(_SyncOnlyLeaf())))
    with pytest.raises(RuntimeError, match=r"sync-only atom.*on the event loop"):
        await arun(tree, max_parallel=2)


async def test_anyn_over_dyn_with_sync_only_inner_raises() -> None:
    tree = AnyN(MEval(ConstCarrier(_SyncOnlyLeaf())))
    with pytest.raises(RuntimeError, match=r"sync-only atom.*on the event loop"):
        await arun(tree, max_parallel=2)


# --- Runtime dispatch: a compiled program as the carrier ----------------


def _count_compiles(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Record every compile the meta atoms make; the outer nu.run's is not seen."""
    import nu.engine.compilation as compilation

    seen: list[object] = []
    real = compilation.compile

    def counting(term, schema):
        seen.append(term)
        return real(term, schema)

    monkeypatch.setattr(compilation, "compile", counting)
    return seen


def test_dyn_drives_a_compiled_program() -> None:
    from nu.lang import Literal

    program = nu_compile(_One())
    value, _ = run(MEval(Literal(program)))
    assert value == 1


async def test_dyn_drives_a_compiled_program_async() -> None:
    from nu.lang import Literal

    program = nu_compile(_One())
    value, _ = await arun(MEval(Literal(program)))
    assert value == 1


def test_dyn_does_not_recompile_a_program(monkeypatch: pytest.MonkeyPatch) -> None:
    import nu

    seen = _count_compiles(monkeypatch)
    assert run(nu.MNu.of(nu.Int(6) * 7).compile().validate().eval())[0] == 42
    assert len(seen) == 1  # MCompile's, and MEval adds none


def test_dyn_compiles_a_term_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import nu

    seen = _count_compiles(monkeypatch)
    assert run(nu.mrun(nu.MNu.of(nu.Int(6) * 7)))[0] == 42
    assert len(seen) == 1


def test_dyn_refuses_a_program_compiled_against_another_schema() -> None:
    from nu.engine import compile as engine_compile
    from nu.lang import Literal, build_schema

    foreign = engine_compile(_One(), build_schema())
    with pytest.raises(EvalPromiseError, match="another schema"):
        run(MEval(Literal(foreign)))


# --- Runtime dispatch: the core laws -----------------------------------


def _lawless():
    """A tree the core laws reject: a Race over two queries."""
    import nu

    return nu.Race(nu.Literal(1), nu.Literal(2))


def test_dyn_runs_the_core_laws_on_a_term() -> None:
    from nu.lang import Literal

    with pytest.raises(ValidationError, match="composition"):
        run(MEval(Literal(_lawless())))


def test_dyn_runs_the_core_laws_on_a_program() -> None:
    from nu.lang import Literal

    with pytest.raises(ValidationError, match="composition"):
        run(MEval(Literal(nu_compile(_lawless()))))


async def test_dyn_runs_the_core_laws_async() -> None:
    from nu.lang import Literal

    with pytest.raises(ValidationError, match="composition"):
        await arun(MEval(Literal(_lawless())))


def test_dyn_core_laws_include_the_meta_ones() -> None:
    # The inner tree holds its own MEval over a stream carrier, which only
    # the meta law (registered into LAWS by nu.meta) rejects.
    from nu.lang import Literal

    with pytest.raises(ValidationError, match="eval_carrier_is_scalar"):
        run(MEval(Literal(MEval(Stream()))))
